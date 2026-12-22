# Smart Waste AI: பயன்பாட்டு வழிகாட்டி (Module by Module)

App: http://localhost:8000 (port 8000 busy-ஆக இருந்தால் `PORT=8010` வைத்து இயக்கவும்)  |  முதல் login: `admin@waste.ai` / `Admin@123` (My Account-ல் உடனே மாற்றவும்)

## 1. System எப்படி வேலை செய்கிறது (பெரிய படம்)

```
 Camera / Photo / Video / ESP32
            │
            ▼
   [1] Detector (YOLOv8n)  ──►  பொருளைக் கண்டுபிடித்து box போடும்
            │
            ▼
   [2] Classifier (waste_cls.pt, Kaggle-ல் train ஆனது)
            │              9 வகை: organic, plastic, metal, paper, glass, cardboard, textile, e-waste, trash
            ▼
   [3] Rules (Settings → Categories)  ──►  Group = Biodegradable அல்லது Non-Biodegradable (Dry)
            │                              + Material, Recyclable, Hazardous, disposal tip
            ▼
   [4] MySQL-ல் சேமிப்பு  ──►  Dashboard, History, Reports, Tracking, Bins, IoT servo command
```

- **Biodegradable:** organic (உணவு, இலை போன்றவை).
- **Non-Biodegradable (Dry):** plastic, metal, paper, glass, e-waste, மற்றவை.
- Confidence குறைவாக இருந்தால் (Settings-ல் உள்ள "Unknown below" அளவுக்குக் கீழே) அந்தப் பொருள் **Unknown** என்று குறிக்கப்படும்.

## 2. Roles: யார் என்ன செய்யலாம்

Menu-வில் ஒவ்வொருவருக்கும் அவர்கள் permission உள்ள pages மட்டுமே தெரியும்.

| Role | Pages / செயல்கள் |
|---|---|
| **Super Admin** | எல்லாமே (19 permissions) |
| **Admin** | Super Admin-ஐப் போலவே, `roles.manage` தவிர |
| **AI Engineer** | Dashboard, Image/Video/Live, Camera Links (பார்க்க), Settings & Categories, Datasets, Training, Models, Tracking, History |
| **Waste Manager** | Dashboard, detect, Tracking, History, **Reports export**, **Waste Ops (பார்க்கவும் மாற்றவும்)**, Stats reset |
| **Operator** | Dashboard, detect, Camera Links (சேர்க்க/நீக்க), Tracking, History, Waste Ops (பார்க்க மட்டும்) |
| **User** | Dashboard, Image/Video/Live detect மட்டும் |
| **Viewer** | Dashboard, Camera Links (பார்க்க), History (பார்க்க) மட்டும் |

புதிதாகப் பதிவு (register) செய்பவர் **User** role-ல் சேருவார். Role-ஐ மாற்ற Admin: **Users & Roles → Role dropdown**.

> **குறிப்பு:** ஒவ்வொரு role-க்கும் உள்ள permissions-ஐ UI-யில் மாற்ற முடியாது (அவை database-ல் `role_permissions` table-ல் இருக்கின்றன). `roles.manage` என்ற permission இருக்கிறது, ஆனால் அதைப் பயன்படுத்தும் page இன்னும் கட்டப்படவில்லை.

## 3. ஒவ்வொரு Module-ம்: என்ன செய்யும், எப்படிப் பயன்படுத்துவது

### Login page
- இடது பக்கம் படம், வலது பக்கம் sign-in card.
- படத்தையும் தலைப்பையும் மாற்ற: **Settings & Categories → Login page** (படிகள் கீழே, Module 7).

### Module 1: Dashboard
**என்ன செய்யும்:** மொத்த detections, Biodegradable / Dry எண்ணிக்கை, metal items, சமீபத்திய detections, material வாரியான வரைபடம்.
1. Login செய்ததும் இதுவே முதல் page.
2. தரவு தானாகப் புதுப்பிக்கப்படும்.
3. **Reset stats** (stats.reset உள்ளவர்கள்) counters-ஐ 0 ஆக்கும்.

### Module 2: Image
**என்ன செய்யும்:** ஒரு படத்தில் உள்ள ஒவ்வொரு கழிவையும் box போட்டு வகைப்படுத்தும்.
1. **Image** → படத்தைத் தேர்ந்தெடுங்கள் அல்லது drag & drop செய்யுங்கள்.
2. சில வினாடிகளில் box போட்ட படமும் அட்டவணையும் வரும்: Object, Material, Group, Confidence, Size, Condition, Contamination, Recyclable, Quality, அகற்றும் வழி.
3. ஒவ்வொரு detection-ம் History-க்குச் சேமிக்கப்படும்.

### Module 3: Video
1. **Video** → video file-ஐ upload செய்யுங்கள்.
2. Server frame-by-frame detect செய்து, box போட்ட video-வையும் சுருக்கத்தையும் தரும்.

### Module 4: Live Camera
1. **Live Camera** → **Start camera** (browser camera-வுக்கு அனுமதி கொடுங்கள்).
2. Live-ஆக box-உம் வகையும் தெரியும்.
3. **முக்கியம்:** Browser webcam `http://localhost`-ல் அல்லது HTTPS-ல் மட்டுமே வேலை செய்யும். வேறு laptop-லிருந்து `http://IP:8000` என்று திறந்தால் camera அனுமதி கிடைக்காது.

### Module 5: Camera Links
**என்ன செய்யும்:** CCTV / IP camera links-ஐச் சேமித்து server-பக்கம் live detect செய்யும்.
1. **Camera Links** → Name, URL (`rtsp://user:pass@192.168.1.10:554/stream`, `http://…/video`, அல்லது USB camera-க்கு `0`) → **Add camera**.
2. Live stream அட்டையில் தெரியும். **Remove** நீக்கும்.

### Module 6: Users & Roles (`users.manage`)
1. **Users & Roles** → ஒவ்வொரு user-க்கும் Role dropdown மூலம் role மாற்றலாம்.
2. **Active / Disabled** button user-ஐ முடக்கும் (முடக்கப்பட்டவர் login செய்ய முடியாது).
3. உங்கள் சொந்தக் கணக்கை மாற்ற முடியாது (தவறுதலாகப் பூட்டிக்கொள்ளாமல் இருக்க).

### Module 7: Settings & Categories (`settings.manage`)
**a) Login page படம்**
1. **Settings & Categories** → மேலே **Login page** அட்டை.
2. **Upload new image** → PNG/JPG/WEBP (அதிகபட்சம் 8 MB, குறைந்தது 300 px). 16:10 அகலப் படம் சிறந்தது.
3. Headline, Tagline எழுதி **Save text**.
4. **Use default** → உங்கள் அசல் படத்துக்குத் திரும்பும்.
5. மாற்றங்கள் உடனே தெரியும் (restart வேண்டாம்). பார்க்க Sign out செய்யுங்கள்.

**b) App settings:** App name, Detection confidence (0.01 முதல் 0.99), Unknown below, Default location, Bin alert %. சேமித்தவுடன் ஓடும் detector-க்கு உடனே பொருந்தும்.

**c) Waste categories / rules:** model கொடுக்கும் label-ஐ keywords உடன் பொருத்தி Group, Material, tip முடிவு செய்யும்.
1. **+ Add category** → Name, Material, Group, Keywords (கமாவால் பிரித்து), Tip.
2. Position சிறியது முதலில் பொருந்தும் (முதலில் பொருந்தியதே வெல்லும்).
3. **Test** பெட்டியில் ஒரு label எழுதிச் சோதிக்கலாம்.
4. **Reset to defaults** ஆரம்ப விதிகளுக்குத் திருப்பும்.

### Module 8: Datasets (`dataset.manage`)
**என்ன செய்யும்:** Training-க்கான படங்களைச் சேகரித்து ஒழுங்குபடுத்தும்.
1. **Create** → dataset பெயர்.
2. Class பெயர் (எ.கா. `plastic`) எழுதி **Choose files** → படங்கள் அல்லது ஒரு `.zip`. அனுப்பிய ஒவ்வொரு படமும் சரிபார்க்கப்படும் (படிக்க முடியாதவை நிராகரிக்கப்படும்).
3. **Download from Kaggle:** `owner/dataset-name` கொடுத்தால் பதிவிறக்கி class வாரியாகச் சேர்க்கும் (KAGGLE_API_TOKEN தேவை).
4. **Remove duplicates:** ஒரே மாதிரிப் படங்களைக் கண்டுபிடித்து நீக்கும்.
5. **Relabel:** தவறாகப் போட்ட label-ஐ மாற்றலாம்.
6. **Split train / val:** train / validation ஆகப் பிரிக்கும் (இது **Training-க்கு முன் கட்டாயம்**).
7. `train.py dataset` என்பது படிக்க மட்டும் (read-only).

### Module 9: Training (`training.manage`)
1. **Training** → Dataset தேர்வு (split செய்தது), Epochs, Image size, Batch → **Start training**.
2. Progress bar, loss/accuracy வரைபடம், முடிவில் confusion matrix தெரியும்.
3. ஒரே நேரத்தில் ஒரு job மட்டுமே ஓடும். RAM 0.8 GB-க்குக் கீழே இருந்தால் தொடங்காது (மற்ற apps-ஐ மூடுங்கள்).
4. முடிந்ததும் புதிய model **Models** page-ல் **"not yet active"** ஆகப் பதிவாகும். இது ஓடும் model-ஐ மாற்றாது.
5. நேரம்: CPU-வில் சில நிமிடங்கள் (சிறிய data) முதல் பல மணி நேரம் (பெரிய data) வரை.

### Module 10: Models (`models.manage`)
1. **Models** → எல்லா versions-ம் accuracy-யோடு தெரியும். புதிதாக வைத்த file-ஐப் பட்டியலில் சேர்க்க **Scan models/ folder**.
2. **Activate** → அந்த model உடனே live ஆகும் (restart வேண்டாம்). பழையது தானாகப் snapshot ஆகச் சேமிக்கப்படும்.
3. **Rollback classifier / Rollback detector** → பழைய version-க்குத் திரும்பலாம்.
4. Notes எழுதலாம், பயன்படாத version-ஐ நீக்கலாம். Inference logs-ம் இங்கே தெரியும்.

### Module 11: Tracking (`tracking.use`)
**என்ன செய்யும்:** Conveyor belt-ல் நகரும் ஒவ்வொரு பொருளையும் ஒரு கோட்டைக் கடக்கும்போது **ஒரு முறை மட்டும்** எண்ணும்.
1. **Tracking** → Line நிலை (0 முதல் 1, இயல்பு 0.5) மற்றும் திசை (x அல்லது y) தேர்வு செய்யுங்கள்.
2. **Upload video & count**, அல்லது Camera Links-ல் உள்ள camera-வைத் தேர்ந்து **Count from camera**.
3. Group வாரியாகவும் Material வாரியாகவும் எண்ணிக்கை live-ஆக வரும்; **Stop** நிறுத்தும்.
4. **வரம்பு:** இப்போதைய detector COCO பொருள்களையே நன்றாகக் கண்டுபிடிக்கும். உண்மையான conveyor-க்கு box செய்யப்பட்ட படங்களில் train செய்த `waste_det.pt` தேவை.

### Module 12: History & Reports (`history.view`, `reports.export`)
1. **History & Reports** → Date, User, Location, Source, Group, Material, Unknown, search ஆகியவற்றால் filter செய்யலாம்.
2. சுருக்கம் (மொத்தம், group/material வாரியாக, சராசரி confidence) காட்டும்.
3. **CSV / Excel / PDF** download (`reports.export` உள்ளவர்கள்).
### Module 15: Audit Log (`audit.view`)
- யார், எப்போது, என்ன செய்தார் என்ற பதிவு: login, user மாற்றம், settings, dataset, training, model activate, export, IoT, backup.
- Filter செய்யலாம், CSV-ஆகப் பதிவிறக்கலாம்.

## 4. முதல் முறை அமைப்பு: படிப்படியாக

1. `.env` file: `DATABASE_URL=mysql+pymysql://root:PASSWORD@localhost:3306/waste_ai` (password-ல் `@ # / :` இருந்தால் `%40 %23 %2F %3A` என்று மாற்றவும்) மற்றும் `JWT_SECRET`.
2. Windows-ல் `run.bat`-ஐ double-click செய்யுங்கள் (Mac/Linux: `./run.sh`). முதல் முறை எல்லாம் தானாக நிறுவப்படும்.
3. http://localhost:8000 → `admin@waste.ai` / `Admin@123`.
4. **Admin password-ஐ மாற்றுங்கள்**, பிறகு Users & Roles-ல் மற்றவர்களுக்கு role கொடுங்கள்.
5. Settings → Login page படம்/தலைப்பு, Default location.
6. Image page-ல் ஒரு படம் போட்டுச் சோதியுங்கள்.
7. தேவைப்பட்டால் Datasets → Training → Models → Activate.


## 5. சிக்கல் வந்தால்

| அறிகுறி | காரணம் / தீர்வு |
|---|---|
| App MySQL-க்குப் பதில் SQLite பயன்படுத்துகிறது | `.env`-ல் `DATABASE_URL` தவறு அல்லது MySQL ஓடவில்லை. `/api/health` `"db":"mysql"` என்று காட்ட வேண்டும். |
| Training தொடங்கவில்லை ("RAM free இல்லை") | மற்ற apps-ஐ மூடுங்கள் (Chrome போன்றவை). |
| Detection மெதுவாக / training நடுவில் நின்றது | RAM நிரம்பியிருக்கிறது (8 GB laptop). Training-ஐ resume செய்ய: `python training/resume.py`. |
| Webcam வேலை செய்யவில்லை | `http://localhost` அல்லது HTTPS தேவை. |
| plastic சில நேரம் தவறாக வருகிறது | Model-ன் துல்லியம் ~95% (plastic கடினமான வகை). Datasets-ல் அதிகப் படங்களைச் சேர்த்து மீண்டும் train செய்யுங்கள். |
| "unsupported command-line flag" செய்தி (browser மேலே) | Automation tool திறந்த Chrome-ன் எச்சரிக்கை. App-ல் பிழை இல்லை. ✕ அழுத்தவும். |
| Docker | இந்த laptop-ல் சோதிக்கப்படவில்லை (Docker நிறுவப்படவில்லை). |

## புதிய வசதிகள்
- **My Account:** password மாற்றலாம். மாற்றியதும் login பக்கத்தின் "Admin login" box மறையும்.
- **Users & Roles:** "Add user" மற்றும் "Reset password" பொத்தான்கள். Settings-ல் self-registration-ஐ நிறுத்தலாம்.
- **Image / Live Camera:** ஒவ்வொரு பொருளுக்கும் எண், crop படம், வகை, அகற்றும் வழி. Classifier 10-class (background உட்பட).
- **Settings & Categories:** "+ Add category" அழுத்தினால் form-க்கு scroll ஆகும்.
