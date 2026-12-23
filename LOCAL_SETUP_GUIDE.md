# Smart Waste AI: Localhost-ல் run செய்வது எப்படி (Beginner guide)

இந்த guide-ஐ மேலிருந்து கீழே ஒவ்வொரு step-ஆகச் செய்யுங்கள். Windows கணினிக்கானது.

---

## 0. என்ன தேவை (ஒருமுறை மட்டும் install செய்ய வேண்டியவை)

| மென்பொருள் | எதற்கு | எங்கே பெறுவது |
|---|---|---|
| **Python 3.10 – 3.12** | Backend (FastAPI + AI) | python.org → Downloads |
| **Node.js LTS** | Frontend (React) | nodejs.org → LTS |
| **MySQL** (விருப்பம்) | Database | இல்லையென்றால் app தானாகவே SQLite பயன்படுத்தும் |

**Python install செய்யும்போது முக்கியம்:** முதல் screen-ல் **"Add python.exe to PATH"** என்பதைத் தேர்வு செய்யுங்கள், பிறகு Install Now அழுத்துங்கள்.

Install சரியாக ஆனதா என்று பார்க்க: Start menu → **cmd** என்று தேடி திறந்து, இவற்றை type செய்யுங்கள்.

```
python --version
node --version
npm --version
```

மூன்றுக்கும் version எண் வந்தால் தயார். "not recognized" என்று வந்தால் அந்த மென்பொருளை மீண்டும் install செய்து, cmd-ஐ மூடி புதிதாகத் திறங்கள்.

கணினி RAM குறைவாக (4–8 GB) இருந்தால், Chrome போன்ற மற்ற பெரிய programs-ஐ மூடிவிட்டு run செய்யுங்கள்.

---

## 1. எளிதான வழி: ஒரே double-click (பரிந்துரைக்கிறேன்)

1. Project folder-ஐத் திறங்கள் (`ponmanisha`).
2. **`run.bat`** மீது double-click செய்யுங்கள்.
3. முதல்முறை 10–20 நிமிடம் ஆகும். அது தானாகவே:
   - `.venv` (Python சூழல்) உருவாக்கும்
   - `requirements.txt`-ல் உள்ள packages-ஐ install செய்யும் (internet தேவை, சுமார் 3 GB)
   - Frontend-ஐ `npm install` + `npm run build` செய்யும்
   - Browser-ல் **http://localhost:8000** திறக்கும்
4. கருப்பு (cmd) window-ஐ **மூடாதீர்கள்**. அது மூடினால் app நின்றுவிடும்.
5. அடுத்த முறை `run.bat` double-click செய்தால் 10 வினாடிகளில் தொடங்கும்.

**முதல் login:**
- Email: `admin@waste.ai`
- Password: `Admin@123`
- உள்ளே சென்றதும் **My Account** பக்கத்தில் password-ஐ மாற்றுங்கள்.

---

## 2. கையால் run செய்வது (Backend + Frontend தனித்தனியாக)

Code-ஐ மாற்றிப் பார்க்க விரும்பினால் இந்த வழி. இரண்டு cmd window தேவை.

### 2.1 முதல்முறை மட்டும்: Backend தயார் செய்தல்

Project folder-ல் cmd திறங்கள். Folder address bar-ல் `cmd` என்று type செய்து Enter அழுத்தினால் அந்த folder-லேயே cmd திறக்கும்.

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

முதல் வரி Python சூழலை உருவாக்கும். இரண்டாவது தேவையான packages-ஐ install செய்யும். பொறுமையாகக் காத்திருங்கள்.

### 2.2 முதல்முறை மட்டும்: Frontend தயார் செய்தல்

```
cd frontend
npm install
cd ..
```

### 2.3 Backend-ஐ தொடங்குதல் (cmd window 1)

```
cd backend
..\.venv\Scripts\python -m uvicorn app:app --host 0.0.0.0 --port 8000
```

கடைசியில் `Uvicorn running on http://0.0.0.0:8000` என்று வந்தால் backend தயார். இந்த window-ஐ திறந்தே வையுங்கள்.

சோதிக்க: browser-ல் http://localhost:8000/api/health திறங்கள். `{"status":"ok", ...}` வர வேண்டும்.

### 2.4 Frontend-ஐ தொடங்குதல் (cmd window 2)

புதிய cmd window திறந்து:

```
cd frontend
npm run dev
```

`Local: http://localhost:5173/` என்று வரும். அதை browser-ல் திறங்கள். இதுதான் developer mode. Code-ஐ save செய்தவுடன் page தானாகவே refresh ஆகும். `/api` கோரிக்கைகள் தானாகவே port 8000 backend-க்குப் போகும்.

### 2.5 இரண்டு வழிகளுக்கும் வித்தியாசம்

| | Address | எப்போது |
|---|---|---|
| Developer mode | http://localhost:5173 | Code மாற்றும்போது (backend 8000-ல் ஓட வேண்டும்) |
| Production-போல | http://localhost:8000 | வெறும் பயன்படுத்த. முதலில் `cd frontend` → `npm run build` ஒருமுறை செய்ய வேண்டும் |

---

## 3. Database (MySQL) பற்றி

**இது கட்டாயம் இல்லை.** MySQL இல்லாவிட்டால் app தானாகவே SQLite (ஒரு கோப்பு) பயன்படுத்தும். எல்லாம் வேலை செய்யும்.

MySQL பயன்படுத்த விரும்பினால்:
1. MySQL install செய்து, `waste_ai` என்ற database உருவாக்குங்கள் (app தானாகவும் உருவாக்கும்).
2. Project folder-ல் `.env.example`-ஐ copy செய்து `.env` என்று பெயர் மாற்றுங்கள்.
3. `.env`-ல் இந்த வரியை நிரப்புங்கள்:
   ```
   DATABASE_URL=mysql+pymysql://root:உங்கள்PASSWORD@localhost:3306/waste_ai
   JWT_SECRET=ஏதாவது-நீண்ட-ரகசிய-சொல்
   ```
4. Password-ல் `@` இருந்தால் `%40` என்று எழுதுங்கள் (`#` → `%23`, `/` → `%2F`).
5. `.env` கோப்பை யாருடனும் பகிராதீர்கள், GitHub-ல் போடாதீர்கள்.

---

## 4. புதிய Chatbot (Assistant) பயன்படுத்துதல்

1. Login செய்தால் ஒவ்வொரு பக்கத்திலும் வலது கீழ் மூலையில் பச்சை chat bubble தெரியும். அதை அழுத்துங்கள்.
2. கேள்வி type செய்யுங்கள்: "Is paper biodegradable?", "Banana peel enna?", "How to use Live Camera?"
3. **பேசிக் கேட்க:** mic button அழுத்தி பேசுங்கள் (EN / த button-ல் ஆங்கிலம் அல்லது தமிழ் தேர்வு). பேசும்போதே எழுத்து தோன்றும். நிறுத்தினால் தானாக அனுப்பப்படும். பதிலைக் கேட்க "Listen" அழுத்துங்கள், அல்லது மேலே உள்ள speaker button-ஐ இயக்குங்கள். (Chrome அல்லது Edge தேவை.)
3. படத்துடன் கேட்க: 🖼 (படம்) button அழுத்தி photo தேர்வு செய்து Send செய்யுங்கள். எத்தனை items, எது Biodegradable, எது Non-Biodegradable என்று count உடன் காட்டும்.
4. **Groq key இல்லாமலும் இது வேலை செய்யும்** (மேலே "Basic mode"). Groq key சேர்த்தால் "Smart mode" ஆகி எந்தக் கேள்விக்கும் நன்றாகப் பதில் சொல்லும்.

### Groq key சேர்ப்பது

1. console.groq.com சென்று இலவசமாக sign up செய்யுங்கள்.
2. **API Keys → Create API Key** அழுத்தி, `gsk_...` என்று தொடங்கும் key-ஐ copy செய்யுங்கள்.
3. App-ல் **Settings & Categories** → **Chatbot (Groq)** பகுதிக்குச் செல்லுங்கள்.
4. Key-ஐ ஒட்டி, **Save & test connection** அழுத்துங்கள். "Works: ... answered in ... ms" என்று பச்சை எழுத்தில் வந்தால் வெற்றி.
5. அந்த key-ஐ யாருக்கும் அனுப்பாதீர்கள். Server-ல் மட்டும் சேமிக்கப்படும், திரையில் மீண்டும் காட்டப்படாது.

(விருப்பம்: `.env`-ல் `GROQ_API_KEY=gsk_...` என்று எழுதியும் கொடுக்கலாம்.)

---

## 5. பொதுவான பிரச்சனைகள் மற்றும் தீர்வுகள்

| பிரச்சனை | காரணம் / தீர்வு |
|---|---|
| `python is not recognized` | Python install செய்யும்போது PATH தேர்வு செய்யவில்லை. மீண்டும் install செய்து "Add to PATH" tick செய்யுங்கள் |
| `Address already in use` / port busy | வேறு app 8000-ஐ பயன்படுத்துகிறது. cmd-ல் `set PORT=8010` செய்து `run.bat` ஓட்டுங்கள். Developer mode என்றால் `--port 8010` கொடுத்து, `frontend/vite.config.js`-ல் `localhost:8000` → `localhost:8010` மாற்றுங்கள் |
| `npm` command கிடைக்கவில்லை | Node.js install செய்து cmd-ஐ புதிதாகத் திறங்கள் |
| Install நடுவில் memory error | மற்ற programs-ஐ மூடிவிட்டு மீண்டும் முயலுங்கள் |
| Login page வரவில்லை / வெற்றுப் பக்கம் | `frontend` folder-ல் `npm run build` செய்யவும், பிறகு backend-ஐ மீண்டும் தொடங்கவும் |
| Webcam வேலை செய்யவில்லை | Browser-ல் camera அனுமதி கொடுங்கள். `http://localhost` அல்லது HTTPS-ல் மட்டுமே வேலை செய்யும் |
| Forgot password mail வரவில்லை | Settings → E-mail (SMTP)-ல் Gmail App password கொடுத்து "Send test e-mail" செய்யுங்கள் |
| Chatbot "Basic mode" | Groq key இன்னும் சேர்க்கவில்லை (மேலே பகுதி 4) |
| Chatbot "Groq rejected the key" | Key தவறு அல்லது காலாவதி. புதிய key உருவாக்குங்கள் |

---

## 6. நிறுத்துவது மற்றும் மீண்டும் தொடங்குவது

- **நிறுத்த:** Backend ஓடும் cmd window-ல் `Ctrl + C` அழுத்துங்கள், பிறகு window-ஐ மூடுங்கள்.
- **மீண்டும் தொடங்க:** `run.bat` double-click செய்யுங்கள் (அல்லது பகுதி 2.3 மற்றும் 2.4).
- Code மாற்றிய பிறகு frontend-க்கு `npm run build` செய்து, backend-ஐ மீண்டும் தொடங்குங்கள்.

---

## 7. இன்னொரு கணினிக்கு மாற்றுவது

1. முழு project folder-ஐ copy செய்யுங்கள் (`models/` உட்பட). **`.venv` மற்றும் `node_modules`-ஐ copy செய்யாதீர்கள்.**
2. அந்தக் கணினியில் Python மற்றும் Node install செய்து, `run.bat` double-click செய்யுங்கள்.
3. விற்கும்போது `.env`, API keys, passwords-ஐ folder-ல் இருந்து நீக்கிவிடுங்கள்.

---

## 8. Friend-க்கு source கொடுக்கும்போது (கொடுப்பவருக்கு)

1. Project folder-ஐ copy செய்து **ZIP** ஆக்குங்கள். அதற்கு முன் இவற்றை **நீக்குங்கள்**:
   - `.venv` folder (பெரியது, அவர் கணினியில் வேலை செய்யாது)
   - `frontend\node_modules` folder
   - `.env` கோப்பு (உங்கள் database password, JWT secret இருக்கும்)
   - `data` folder (உங்கள் test data, `restart_server.ps1`-ல் tokens உள்ளன)
   - `.git` folder (விரும்பினால்)
2. **`models` folder-ஐ கட்டாயம் சேர்க்கவும்**. அதில் AI model (`waste_cls.pt`) உள்ளது. GitHub-ல் இது இல்லை, அதனால் GitHub-லிருந்து download செய்தால் detection சரியாக வேலை செய்யாது.
3. ZIP-ஐ Google Drive / WhatsApp வழியாகக் கொடுங்கள்.

## 9. Friend செய்ய வேண்டியது (ஐந்தே படிகள்)

1. ZIP-ஐ Extract செய்யுங்கள் (எ.கா. `D:\waste-ai`).
2. **Python 3.10–3.12** (install செய்யும்போது *Add python.exe to PATH* tick) மற்றும் **Node.js LTS** install செய்யுங்கள். cmd-ல் `python --version`, `node --version` சரிபாருங்கள்.
3. Folder-ல் **`run.bat`** double-click செய்யுங்கள். முதல்முறை 10–20 நிமிடம் ஆகும் (internet வேண்டும்). கருப்பு window-ஐ மூடாதீர்கள்.
4. Browser தானாகத் திறக்கும் (**http://localhost:8000**). இல்லையென்றால் கைமுறையாகத் திறங்கள்.
5. Login: `admin@waste.ai` / `Admin@123`, பிறகு My Account-ல் password மாற்றுங்கள்.

Database தனியாக install செய்ய வேண்டாம், SQLite தானாக உருவாகும். Chatbot-க்கு Groq key விருப்பம் (பகுதி 4).
