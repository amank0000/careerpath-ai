from datetime import datetime, timedelta, timezone
from typing import Optional
import os, re, json, urllib.request, urllib.error

from fastapi import FastAPI, Depends, HTTPException, Response, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import create_engine, String, Integer, Float, Boolean, DateTime, ForeignKey, Text, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker, Session
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError
import jwt
from dotenv import load_dotenv

load_dotenv()
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE_URL = os.getenv('DATABASE_URL', f"sqlite:///{os.path.join(BASE_DIR, 'careerpath.db')}")
connect_args = {'check_same_thread': False} if DATABASE_URL.startswith('sqlite') else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
SECRET_KEY = os.getenv('SECRET_KEY', 'change-this-secret-before-deployment-' + 'careerpath')
ALGORITHM = 'HS256'
COOKIE_SECURE = os.getenv('COOKIE_SECURE', 'false').lower() == 'true'
COOKIE_SAMESITE = os.getenv('COOKIE_SAMESITE', 'lax').lower()
password_hash = PasswordHasher()

class Base(DeclarativeBase): pass

class User(Base):
    __tablename__ = 'users'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default='student')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))
    profile: Mapped[Optional['Profile']] = relationship(back_populates='user', uselist=False, cascade='all, delete-orphan')
    assessments: Mapped[list['Assessment']] = relationship(back_populates='user', cascade='all, delete-orphan')

class Profile(Base):
    __tablename__ = 'profiles'
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), unique=True)
    current_class: Mapped[str] = mapped_column(String(40), default='Class 12')
    location: Mapped[str] = mapped_column(String(120), default='')
    subjects: Mapped[str] = mapped_column(Text, default='[]')
    interests: Mapped[str] = mapped_column(Text, default='[]')
    skills: Mapped[str] = mapped_column(Text, default='[]')
    budget: Mapped[str] = mapped_column(String(40), default='Any')
    goal: Mapped[str] = mapped_column(Text, default='')
    user: Mapped['User'] = relationship(back_populates='profile')

class Assessment(Base):
    __tablename__ = 'assessments'
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'))
    answers: Mapped[str] = mapped_column(Text)
    scores: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))
    user: Mapped['User'] = relationship(back_populates='assessments')

class CatalogResource(Base):
    __tablename__ = 'catalog_resources'
    id: Mapped[int] = mapped_column(primary_key=True)
    category: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text)
    url: Mapped[str] = mapped_column(String(1000))
    created_by: Mapped[int] = mapped_column(ForeignKey('users.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))

class SavedItem(Base):
    __tablename__ = 'saved_items'
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'))
    item_type: Mapped[str] = mapped_column(String(40))
    item_key: Mapped[str] = mapped_column(String(160))
    title: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))

Base.metadata.create_all(engine)

app = FastAPI(title='CareerPath AI API', version='1.0.0', description='SIH25094 student guidance platform')
app.add_middleware(CORSMiddleware, allow_origins=os.getenv('CORS_ORIGINS', 'http://localhost:5173').split(','), allow_credentials=True, allow_methods=['*'], allow_headers=['*'])

def get_db():
    db = SessionLocal()
    try: yield db
    finally: db.close()

class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

class LoginIn(BaseModel):
    email: EmailStr
    password: str

class ProfileIn(BaseModel):
    current_class: str = 'Class 12'
    location: str = ''
    subjects: list[str] = []
    interests: list[str] = []
    skills: list[str] = []
    budget: str = 'Any'
    goal: str = ''

class AssessmentIn(BaseModel):
    answers: dict[str, str]

class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    language: str = 'auto'

class SaveIn(BaseModel):
    item_type: str
    item_key: str
    title: str

class AdminItemIn(BaseModel):
    category: str
    title: str
    description: str
    url: str

# Curated pathway guidance. Admission, fees and eligibility must always be checked with the official institution.
PATHWAYS = [
 {'id':'computer-science','name':'Computer Science & IT','stream':'Science / Mathematics','courses':['B.Tech Computer Science','BCA','B.Sc. Computer Science','B.Sc. Information Technology'],'careers':['Software Developer','Web Developer','Data Analyst','Cybersecurity Associate'],'skills':['Programming','Problem solving','Databases','Communication'],'higher_study':['MCA','M.Sc. Computer Science','M.Tech'],'exams':['Relevant university entrance tests','JEE Main (for participating engineering institutions)'],'why':'A strong option for students who enjoy logical reasoning, mathematics, computers and building digital products.'},
 {'id':'health-sciences','name':'Health & Life Sciences','stream':'Science / Biology','courses':['B.Sc. Nursing','B.Pharm','B.Sc. Biotechnology','B.Sc. Life Sciences'],'careers':['Healthcare professional (role-specific qualification required)','Lab technologist','Research assistant','Pharmaceutical associate'],'skills':['Biology','Careful observation','Communication','Scientific method'],'higher_study':['M.Sc. Life Sciences','M.Pharm','Relevant professional qualifications'],'exams':['NEET-UG for applicable medical programmes','Institution-specific entrance/admission processes'],'why':'May suit students interested in biology, health, laboratory work and improving wellbeing.'},
 {'id':'commerce-business','name':'Commerce & Business','stream':'Commerce / Any eligible stream','courses':['B.Com.','BBA','Bachelor of Economics','Bachelor of Financial Markets'],'careers':['Accounts assistant','Business operations associate','Banking associate','Marketing executive'],'skills':['Numeracy','Financial literacy','Communication','Excel and data skills'],'higher_study':['M.Com.','MBA','CA / CMA / CS pathways (separate professional requirements apply)'],'exams':['Professional body examinations','Institution-specific entrance/admission processes'],'why':'May suit students interested in business, finance, markets, management and entrepreneurship.'},
 {'id':'humanities-social','name':'Humanities & Social Sciences','stream':'Arts / Humanities / Any eligible stream','courses':['B.A. Psychology','B.A. Political Science','B.A. Sociology','B.A. English'],'careers':['Research assistant','Content and communications associate','Social-sector programme associate','Public policy assistant'],'skills':['Writing','Research','Critical thinking','Empathy'],'higher_study':['M.A. in a chosen discipline','MSW','Law (subject to applicable admission rules)'],'exams':['Institution-specific entrance/admission processes','Relevant law entrance tests for law programmes'],'why':'May suit students interested in people, society, public issues, communication and research.'},
 {'id':'vocational-design','name':'Vocational, Design & Applied Skills','stream':'Any stream, depending on programme eligibility','courses':['Diploma / certificate programmes','B.Voc. programmes','Design and applied technology programmes'],'careers':['Technician','UI/UX design associate','Digital marketing associate','Skilled trade professional'],'skills':['Hands-on practice','Digital skills','Creativity','Problem solving'],'higher_study':['Advanced diploma','B.Voc. / relevant degree','Industry certifications'],'exams':['Institute-specific admission and skill assessments'],'why':'May suit students who prefer practical learning, applied skills and shorter routes into work.'}
]

OFFICIAL_LINKS = [
 {'id':'aishe','category':'college','title':'AISHE – All India Survey on Higher Education','description':'Official Ministry of Education source for higher-education institution information and reports. Use it to research institutions; confirm current course and admission details with each college.','url':'https://aishe.gov.in/'},
 {'id':'nsp','category':'scholarship','title':'National Scholarship Portal','description':'Government portal for scholarship schemes, applications, notifications and scheme-specific eligibility. Check the current scheme guidelines before applying.','url':'https://scholarships.gov.in/'},
 {'id':'mybharat','category':'opportunity','title':'MY Bharat','description':'Government youth platform with volunteering, experiential learning and youth opportunities. Availability varies by programme.','url':'https://mybharat.gov.in/'},
 {'id':'ncs','category':'opportunity','title':'National Career Service','description':'Ministry of Labour and Employment portal for jobseeker services, career information and employment opportunities.','url':'https://www.ncs.gov.in/'},
 {'id':'swayam','category':'learning','title':'SWAYAM','description':'Government of India online learning platform offering courses across disciplines. Course schedules and certificates have individual conditions.','url':'https://swayam.gov.in/'},
 {'id':'skillindia','category':'learning','title':'Skill India Digital Hub','description':'Explore skill-development programmes and training information through the official platform.','url':'https://www.skillindiadigital.gov.in/'},
 {'id':'nta','category':'exam','title':'National Testing Agency','description':'Official updates and information for examinations conducted by NTA. Always verify the relevant exam bulletin and dates.','url':'https://nta.ac.in/'},
 {'id':'ugc','category':'college','title':'University Grants Commission','description':'Check recognised higher education institutions, regulations and official notices.','url':'https://www.ugc.gov.in/'}
]

QUIZ = [
 {'id':'q1','question':'Which kind of activity sounds most interesting?','options':['Solving logical or mathematical problems','Understanding people and society','Managing money or a business','Building or repairing practical things']},
 {'id':'q2','question':'Which subject area do you enjoy most?','options':['Mathematics, physics or computing','Biology or health sciences','Economics, accounts or business','Languages, history or social sciences']},
 {'id':'q3','question':'Which work environment appeals to you?','options':['Technology, engineering or research lab','Healthcare, laboratory or field research','Office, business or finance','Creative studio, community or field work']},
 {'id':'q4','question':'What would you most like to create or contribute?','options':['A useful app, machine or technical solution','Better health and scientific understanding','A successful business or financial solution','A positive social, cultural or creative impact']},
 {'id':'q5','question':'How do you prefer to learn?','options':['Experiments, logic and structured problem-solving','Observation, biology and practical science','Case studies, numbers and real-world business','Reading, discussion, creativity and projects']}
]
QUIZ_MAP = {'q1':[0,3,2,4], 'q2':[0,1,2,3], 'q3':[0,1,2,3], 'q4':[0,1,2,3], 'q5':[0,1,2,3]}

def current_user(request: Request, db: Session = Depends(get_db)):
    token = request.cookies.get('careerpath_session')
    if not token: raise HTTPException(401, 'Please sign in to continue.')
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM]); user_id = int(payload['sub'])
    except (jwt.InvalidTokenError, ValueError, KeyError): raise HTTPException(401, 'Session expired. Please sign in again.')
    user = db.get(User, user_id)
    if not user: raise HTTPException(401, 'Account not found.')
    return user

def admin_user(user: User = Depends(current_user)):
    if user.role != 'admin': raise HTTPException(403, 'Administrator access required.')
    return user

def user_dict(user: User):
    p = user.profile
    return {'id':user.id,'name':user.name,'email':user.email,'role':user.role,'profile':({'current_class':p.current_class,'location':p.location,'subjects':json.loads(p.subjects),'interests':json.loads(p.interests),'skills':json.loads(p.skills),'budget':p.budget,'goal':p.goal} if p else None)}

def set_session(response: Response, user: User):
    token = jwt.encode({'sub':str(user.id),'exp':datetime.now(timezone.utc)+timedelta(days=7)}, SECRET_KEY, algorithm=ALGORITHM)
    response.set_cookie('careerpath_session', token, httponly=True, secure=COOKIE_SECURE, samesite=COOKIE_SAMESITE, max_age=7*24*3600, path='/')

@app.get('/api/health')
def health(): return {'status':'ok','service':'CareerPath AI API','version':'1.0.0'}

@app.post('/api/auth/register')
def register(data: RegisterIn, response: Response, db: Session = Depends(get_db)):
    email = data.email.lower().strip()
    if db.scalar(select(User).where(User.email==email)): raise HTTPException(409,'An account with this email already exists.')
    user = User(name=data.name.strip(),email=email,password_hash=password_hash.hash(data.password),role='student')
    db.add(user); db.flush(); db.add(Profile(user_id=user.id)); db.commit(); db.refresh(user); set_session(response,user)
    return {'user':user_dict(user)}

@app.post('/api/auth/login')
def login(data: LoginIn, response: Response, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email==data.email.lower().strip()))
    if not user:
        raise HTTPException(401,'Email or password is incorrect.')
    try:
        password_hash.verify(user.password_hash, data.password)
    except (VerifyMismatchError, VerificationError):
        raise HTTPException(401,'Email or password is incorrect.')
    set_session(response,user); return {'user':user_dict(user)}

@app.post('/api/auth/logout')
def logout(response: Response):
    response.delete_cookie('careerpath_session',path='/'); return {'ok':True}

@app.get('/api/auth/me')
def me(user: User = Depends(current_user)): return {'user':user_dict(user)}

@app.put('/api/profile')
def update_profile(data: ProfileIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = user.profile or Profile(user_id=user.id)
    p.current_class=data.current_class[:40]; p.location=data.location[:120]; p.subjects=json.dumps(data.subjects[:20]); p.interests=json.dumps(data.interests[:30]); p.skills=json.dumps(data.skills[:30]); p.budget=data.budget[:40]; p.goal=data.goal[:500]
    db.add(p); db.commit(); db.refresh(user); return {'user':user_dict(user)}

@app.get('/api/quiz')
def get_quiz(user: User = Depends(current_user)): return {'questions':QUIZ}

@app.post('/api/assessment')
def submit_assessment(data: AssessmentIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if len(data.answers) < len(QUIZ): raise HTTPException(400,'Please answer every assessment question.')
    scores=[0,0,0,0,0]
    for qid, answer in data.answers.items():
        q=next((x for x in QUIZ if x['id']==qid),None)
        if not q or answer not in q['options']: raise HTTPException(400,'Invalid assessment answer.')
        idx=q['options'].index(answer); scores[QUIZ_MAP[qid][idx]] += 2
    result={'computer-science':scores[0],'health-sciences':scores[1],'commerce-business':scores[2],'humanities-social':scores[3],'vocational-design':scores[4]}
    record=Assessment(user_id=user.id,answers=json.dumps(data.answers),scores=json.dumps(result)); db.add(record); db.commit()
    return {'scores':result,'top_pathways':sorted(result,key=result.get,reverse=True)[:3],'explanation':'Scores reflect your selected interests and preferences. They are guidance signals, not an aptitude diagnosis or a guarantee of admission or career success.'}

def recommendations_for(user: User, db: Session):
    p=user.profile
    latest=db.scalar(select(Assessment).where(Assessment.user_id==user.id).order_by(Assessment.created_at.desc()))
    scores=json.loads(latest.scores) if latest else {}
    interests=[x.lower() for x in (json.loads(p.interests) if p else [])]
    subjects=[x.lower() for x in (json.loads(p.subjects) if p else [])]
    goal=(p.goal.lower() if p else '')
    scored=[]
    for item in PATHWAYS:
        score=float(scores.get(item['id'],0))
        hay=' '.join([item['name'],item['stream'],*item['courses'],*item['careers'],*item['skills']]).lower()
        matches=[x for x in interests+subjects if x and (x in hay or any(w in hay for w in x.split() if len(w)>3))]
        score += min(5,len(matches))*1.5
        if goal and any(w in hay for w in re.findall(r'[a-z]{4,}',goal)): score += 2
        scored.append({**item,'score':round(score,1),'matched_signals':matches[:4]})
    scored.sort(key=lambda x:x['score'],reverse=True)
    return scored

@app.get('/api/recommendations')
def recommendations(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return {'recommendations':recommendations_for(user,db),'note':'Recommendations are explainable guidance based on your profile and assessment. Confirm admission requirements with the institution.'}

@app.get('/api/roadmap/{pathway_id}')
def roadmap(pathway_id: str, user: User = Depends(current_user)):
    item=next((x for x in PATHWAYS if x['id']==pathway_id),None)
    if not item: raise HTTPException(404,'Pathway not found.')
    return {'pathway':item,'steps':[{'title':'Explore the subject','detail':'Review course syllabi, programme duration and official eligibility.'},{'title':'Compare institutions','detail':'Use official college directories and verify current admission notices.'},{'title':'Build foundational skills','detail':'Start with the suggested skills and beginner learning resources.'},{'title':'Apply for financial support','detail':'Review current scholarship notices and scheme guidelines.'},{'title':'Gain experience','detail':'Explore projects, internships and recognised skill programmes.'},{'title':'Plan the next qualification','detail':'Review higher-study and career options as your interests develop.'}]}

@app.get('/api/catalog')
def catalog(user: User = Depends(current_user), db: Session = Depends(get_db)):
    custom=[{'id':f'custom-{x.id}','category':x.category,'title':x.title,'description':x.description,'url':x.url} for x in db.scalars(select(CatalogResource).order_by(CatalogResource.created_at.desc())).all()]
    return {'pathways':PATHWAYS,'resources':OFFICIAL_LINKS+custom,'quiz':QUIZ,'data_notice':'Pathway descriptions are general guidance. External official portals are provided for current institutional, scholarship, examination and opportunity information. No live admission or scholarship availability is asserted.'}

@app.get('/api/dashboard')
def dashboard(user: User = Depends(current_user), db: Session = Depends(get_db)):
    latest=db.scalar(select(Assessment).where(Assessment.user_id==user.id).order_by(Assessment.created_at.desc()))
    saved=db.scalars(select(SavedItem).where(SavedItem.user_id==user.id).order_by(SavedItem.created_at.desc())).all()
    recs=recommendations_for(user,db)
    return {'user':user_dict(user),'assessment_completed':latest is not None,'saved_count':len(saved),'saved':[{'id':x.id,'item_type':x.item_type,'item_key':x.item_key,'title':x.title} for x in saved],'top_recommendations':recs[:3],'next_steps':['Complete your student profile','Take the interest assessment','Explore a recommended career pathway','Check official scholarships and opportunities']}

@app.post('/api/saved')
def save_item(data: SaveIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if data.item_type not in ['pathway','resource','college','scholarship','job']: raise HTTPException(400,'Unsupported saved item type.')
    existing=db.scalar(select(SavedItem).where(SavedItem.user_id==user.id,SavedItem.item_key==data.item_key))
    if existing: db.delete(existing); db.commit(); return {'saved':False}
    db.add(SavedItem(user_id=user.id,item_type=data.item_type,item_key=data.item_key,title=data.title[:200])); db.commit(); return {'saved':True}

# Small retrieval corpus: factual claims are deliberately limited and point users to official sources.
def _terms(value: str):
    words=re.findall(r'[a-z]{3,}',value.lower())
    normalized=[]
    for word in words:
        if word.endswith('ies') and len(word)>4: word=word[:-3]+'y'
        elif word.endswith('s') and len(word)>4 and not word.endswith('ss'): word=word[:-1]
        normalized.append(word)
    return set(normalized)

def retrieve_context(query: str):
    q=_terms(query)
    docs=[]
    for x in PATHWAYS:
        text=f"{x['name']}. Courses: {', '.join(x['courses'])}. Careers: {', '.join(x['careers'])}. Skills: {', '.join(x['skills'])}. Higher studies: {', '.join(x['higher_study'])}. {x['why']}"
        docs.append({'title':x['name'],'text':text,'url':''})
    for x in OFFICIAL_LINKS: docs.append({'title':x['title'],'text':x['description'],'url':x['url']})
    ranked=[]
    for d in docs:
        words=_terms(d['title']+' '+d['text']); score=len(q & words)
        if score: ranked.append((score,d))
    return [x[1] for x in sorted(ranked,key=lambda z:z[0],reverse=True)[:5]]

def local_answer(message: str, docs: list, language: str):
    low=message.lower()
    if language=='hi' or any(w in low for w in ['मुझे','कैसे','क्या','हिंदी']):
        intro='मैं आपके प्रोफ़ाइल और उपलब्ध मार्गदर्शन के आधार पर मदद कर सकता/सकती हूँ।'
        if docs: return intro+'\n\nसंबंधित जानकारी:\n'+'\n'.join(f"• {d['title']}: {d['text']}" for d in docs[:3])+'\n\nप्रवेश, पात्रता और अंतिम तिथियों की पुष्टि आधिकारिक वेबसाइट पर करें।'
        return intro+' कृपया अपनी कक्षा, रुचि और लक्ष्य बताएं ताकि मैं बेहतर सुझाव दे सकूँ।'
    if not docs: return 'I can help with courses, career pathways, government college discovery, scholarships and learning resources. Tell me your current class, subjects, location and interests. I do not have live admission or vacancy data; please verify dates and eligibility on official portals.'
    return 'Here is guidance from the platform knowledge base:\n\n'+'\n'.join(f"• **{d['title']}** — {d['text']}"+(f" Source: {d['url']}" if d['url'] else '') for d in docs[:4])+'\n\nPlease verify current eligibility, fees, deadlines and availability with the relevant official institution or portal. These suggestions are informational, not a guarantee of admission or employment.'

def optional_llm_answer(message: str, docs: list, language: str):
    api_key=os.getenv('OPENAI_API_KEY'); base=os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1').rstrip('/'); model=os.getenv('OPENAI_MODEL','gpt-4o-mini')
    if not api_key: return None
    context='\n'.join(f"{d['title']}: {d['text']} {d['url']}" for d in docs)
    payload={'model':model,'temperature':0.2,'messages':[{'role':'system','content':'You are CareerPath AI, a cautious Indian education and career guidance assistant. Answer in the user requested language. Use ONLY the supplied context for factual claims about schemes, colleges, eligibility, exams and opportunities. If information is missing, say so and direct the user to official sources. Never invent deadlines, fees, cutoffs, admission status or scholarship eligibility. Explain recommendations as options, not certainties.\nCONTEXT:\n'+context},{'role':'user','content':message}]}
    req=urllib.request.Request(base+'/chat/completions',data=json.dumps(payload).encode(),headers={'Authorization':'Bearer '+api_key,'Content-Type':'application/json'},method='POST')
    try:
        with urllib.request.urlopen(req,timeout=20) as r: data=json.loads(r.read().decode())
        return data['choices'][0]['message']['content']
    except Exception: return None

@app.post('/api/chat')
def chat(data: ChatIn, user: User = Depends(current_user)):
    docs=retrieve_context(data.message); answer=optional_llm_answer(data.message,docs,data.language) or local_answer(data.message,docs,data.language)
    return {'answer':answer,'sources':[{'title':d['title'],'url':d['url']} for d in docs if d['url']],'mode':'llm+retrieval' if os.getenv('OPENAI_API_KEY') else 'local-retrieval','disclaimer':'Verify time-sensitive information on official sources.'}

@app.get('/api/admin/overview')
def admin_overview(user: User = Depends(admin_user), db: Session = Depends(get_db)):
    return {'users':db.query(User).count(),'assessments':db.query(Assessment).count(),'saved_items':db.query(SavedItem).count(),'resources':len(OFFICIAL_LINKS)+db.query(CatalogResource).count()}

@app.get('/api/admin/users')
def admin_users(user: User = Depends(admin_user), db: Session = Depends(get_db)):
    return {'users':[{'id':u.id,'name':u.name,'email':u.email,'role':u.role,'created_at':u.created_at.isoformat()} for u in db.scalars(select(User).order_by(User.created_at.desc()).limit(100)).all()]}

@app.get('/api/admin/resources')
def admin_list_resources(user: User = Depends(admin_user), db: Session = Depends(get_db)):
    rows=db.scalars(select(CatalogResource).order_by(CatalogResource.created_at.desc())).all()
    return {'resources':[{'id':x.id,'category':x.category,'title':x.title,'description':x.description,'url':x.url} for x in rows]}

@app.post('/api/admin/resources')
def admin_add_resource(data: AdminItemIn, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    if data.category not in ['college','scholarship','opportunity','learning','exam']: raise HTTPException(400,'Invalid category.')
    if not data.url.startswith('https://'): raise HTTPException(400,'Only HTTPS source URLs are accepted.')
    row=CatalogResource(category=data.category,title=data.title[:160],description=data.description[:500],url=data.url,created_by=user.id)
    db.add(row); db.commit(); db.refresh(row)
    return {'ok':True,'id':row.id,'message':'Resource saved.'}

@app.delete('/api/admin/resources/{resource_id}')
def admin_delete_resource(resource_id: int, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    row=db.get(CatalogResource,resource_id)
    if not row: raise HTTPException(404,'Resource not found.')
    db.delete(row); db.commit(); return {'ok':True}
