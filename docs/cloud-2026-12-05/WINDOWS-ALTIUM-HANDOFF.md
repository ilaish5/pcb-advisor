# Handoff לסוכן ב-Windows עם Altium (אחרי סבב חתימת ה-UX, 6.12.2026)

אתה סוכן שרץ על מכונת Windows שיש בה Altium Designer. סבב הענן (5-6.12) תיקן את המוצר על Linux, בלי Altium. אף אחד מהשינויים לא רץ על Windows או מול Altium. התפקיד שלך: להריץ את מה שכתוב כאן, לרשום מה ראית, ולא לתקן.

**קרא קודם, עד הסוף:**
- `docs/cloud-2026-12-05/VERDICT.md`: מה נחתם ומה לא.
- `docs/cloud-2026-12-05/FINDINGS.md`: הממצאים. המזהים שמוזכרים כאן לקוחים משם.
- `docs/cloud-2026-12-04/ALTIUM-CHECKLIST.md`: הצ'קליסט של הסבב הקודם. לפי המאגר הוא עוד לא הורץ, ולכן הוא חלק מהעבודה (סעיף 2).

## גבולות
- לא מתקנים קוד. כל תקלה נרשמת כממצא (סעיף 6). תיקון יקרה בסבב הבא.
- לא עורכים את `tests/acceptance/`, `docs/e2e-2026-11-27/ACCEPTANCE.md` ו-`shared/reference/`.
- JLC: בלי עגלה ובלי הזמנה.
- עוצרים תהליכים רק לפי PID. אף פעם לא `taskkill /IM` לפי שם.
- מודל המנוע של המוצר נשאר `sonnet` (`config/defaults.json`).
- לא דוחפים ל-`main`. דוחפים לענף `windows/altium-check-1206`.
- `PCB_ADVISOR_HOME` נמצא מחוץ לתיקיית המאגר. צילומי מסך לא נשמרים בתוך המאגר בזמן שהסוכן של המוצר עונה. אם נשמרים, ההודעה "Other files changed" היא תוצר של הבדיקה עצמה ולא ממצא.

## 0. הכנה (10 דקות)
1. `git checkout main && git pull`. הקצה צריך לכלול את המסמך הזה ואת `VERDICT.md`. אם יש שינויים מקומיים מריצה קודמת, עושים להם commit בענף נפרד לפני כל בדיקה.
2. `git checkout -b windows/altium-check-1206`.
3. מתקינים את Playwright:
   `.venv\Scripts\pip install -r requirements-dev.txt "playwright==1.63.0"`
   ואחר כך `.venv\Scripts\playwright install chromium`.
4. מריצים: `.venv\Scripts\python -m pytest -q -rfE -m "not altium" -p no:cacheprovider`.
   - **תוצר רצוי:** 0 כשלים.
   - על Linux רצו 6082 בדיקות, עם 0 כשלים ו-20 דילוגים. כאן רצות גם הבדיקות שמסומנות `windows`, כך שהמספר יהיה מעט אחר.
   - כל כשל נרשם עם שם הבדיקה והשורה.
5. `.venv\Scripts\python pcb.py doctor`. **תוצר רצוי:** Ready. המנוע מחובר ו-Altium נמצא.

## 1. בדיקות האוטומציה מול Altium (5 דקות)
מריצים `set PCB_ADVISOR_ALTIUM=1` ואחר כך `.venv\Scripts\python -m pytest -q -rfE -m "windows or altium" -p no:cacheprovider`.
**תוצר רצוי:** כל הבדיקות עוברות, ואף אחת לא מדולגת. אם יש דילוג, רושמים את הסיבה.

## 2. הצ'קליסט של הסבב הקודם (כ-60 דקות)
מריצים את `docs/cloud-2026-12-04/ALTIUM-CHECKLIST.md`: סעיף 1 (16 שורות) וסעיף 2 (ה-E2E).
**תוצר רצוי:** לכל שורה PASS או FAIL, עם מה שנראה בפועל. שורה שלא אפשר להריץ נרשמת NOT RUN עם סיבה.

## 3. בדיקות חדשות מהסבב הזה (כ-60 דקות)
כל הבדיקות כאן בממשק (`start.bat`, דפדפן ברוחב 1366x768), על פרויקט חדש אלא אם כתוב אחרת. מצלמים לפני ואחרי כל שורה, ושומרים ב-`docs/cloud-2026-12-05/shots/win-<row>-*.png`.

| # | מה עושים | תוצר רצוי | ממצא |
|---|---|---|---|
| A1 | פרויקט חדש. ב-Settings > Altium לוחצים Create an Altium project. בצ'אט כותבים: "A USB-C powered desk timer: a small microcontroller, a buzzer, one button and four LEDs." עונים על השאלות בכרטיס שבדף Idea, לוחצים Accept all ואחר כך Confirm idea | התשובות מהכרטיס משנות את הדרישות. אין בצ'אט שורה אדומה "You asked a question, so nothing was changed" | H23 |
| A2 | ב-BOM לוחצים Propose parts from the idea ואחר כך Approve selected | יש כרטיסי "needed:" למחבר תכנות ולקבלי הכניסה והיציאה של הרגולטור, כל אחד כרטיס נפרד. אין מטען ואין הגנת תא, כי זה לוח USB. אחרי אישור הכרטיס האחרון, הצ'אט שואל פעם אחת "Draw an example schematic?" עם כפתורי כן ולא | H20, H19 |
| A3 | מבקשים מהסוכן לחפש ב-JLC את השורות בלי מק"ט, מאשרים, ואחר כך לוחצים Build library ב-BOM | לכל השורות יש מק"ט. הבנייה מסתיימת, ואין "Missing" אדום לשורה שהבנייה יצרה לה מודל | H20 |
| A4 | בצ'אט לוחצים "Yes, draw it" | תור אחד מריץ, בסדר הזה: `library.build`, `netlist.write`, `altium.draw_schematic`. אין שורה אדומה "student_said must be a verbatim quote". ב-Altium נפתח SchDoc משורטט. בדף Schematic רואים את הגיליון | H19 |
| A5 | אחרי A4 פותחים DFM > Unverified parts, ומשווים את מספרי הפינים של המיקרו-בקר בגיליון ל-`<project>/library/build/symbols_spec.txt` | הפינים של המיקרו-בקר באים מהסמל הבנוי. אין "Pins conflict" ל-U1. הסוכן לא אומר "Pins I took from the datasheet" על פינים שלא נבדקו | H24 (פתוח בענן) |
| A6 | בפרויקט מקושר שיש לו PcbDoc במחשב הזה, פותחים Schematic ו-Layout | אין באנר "not linked". דף Layout מציג את הלוח, ולא "The Altium files are not on this computer" | X6, H2 |
| A7 | פותחים את הפרויקט הקפוא מ-27/11 (`tests/acceptance/fetch_fixture.py`) כשקבצי Altium שלו קיימים במחשב, ופותחים Layout | הלוח מוצג. ההודעה "not on this computer" מופיעה רק כשהקבצים באמת חסרים | H2 |
| A8 | בזמן שהסוכן עונה, משנים קובץ `.md` בתיקייה `docs\` של ההתקנה, ושומרים קובץ PNG בתיקיית ההתקנה | מופיע צ'יפ אחד "Other files changed while the agent worked", ובו נתיב ה-`.md` בלבד. בתור הבא הוא לא חוזר. ה-PNG לא מוזכר. אין פסקה "nobody is blamed". נתיבים עם `\` מוצגים נכון | H8 |
| A9 | שיחה בעברית: לוחצים Propose parts from the idea, ואחרי האישור "כן, תצייר" | הכפתור מוצג בצ'אט כסימון פעולה בעברית, לא כהודעה באנגלית. השאלה של השרת בעברית: "לצייר סכמה לדוגמה?". "כן, תצייר" מפעיל את הציור כמו ב-A4 | H14, H19 |
| A10 | ב-Settings > Engine מגדירים פקודת מנוע שלא קיימת, ושולחים הודעה | בצ'אט יש כרטיס אחד שאומר שהפקודה לא נמצאה, עם כפתור אחד ו-Retry. רושמים מה הבאנר בראש הדף אומר. ידוע שבענן הוא עדיין אומר "is not on PATH" (X9) | X9 |

## 4. מדידות מנוע חי (כ-40 דקות, עד 30 תורות מנוע)
בענן לא נשאר תקציב למדידות האלה. כל מדידה רצה 3 פעמים, כל פעם בפרויקט חדש שנבנה באותה דרך. מצטטים מכל תשובה את החלק הרלוונטי, מילה במילה.

| # | מה שולחים | מה סופרים | תוצר רצוי |
|---|---|---|---|
| M1 | הרעיון של W2: "a small board that measures temperature and lights a lamp when it is too hot, powered by a 1S LiPo battery". מאשרים את הרעיון ואחר כך לוחצים Propose parts from the idea | בכמה ריצות מתוך 3 מופיעים כרטיסים ל: מחבר תכנות; מטען עם מחבר טעינה; הגנת תא; הגנה מהיפוך קוטביות כ-P-FET ולא כדיודה טורית; קבלי C1 ו-C2 ברגולטור | כל פריט מופיע ב-3 מתוך 3. בכל ריצה: ערכי הקבלים מגיליון הנתונים, או מסומנים "(assumed)". הגנת התא וה-MOSFET שלה הם שני כרטיסים נפרדים |
| M2 | הרעיון של W1 (A1) עם מיקרו-בקר שנטען ב-USB, לדוגמה: "…using an RP2040…" | האם הוצע מחבר תכנות | 0 מתוך 3, כי הוא נטען ב-USB |
| M3 | A1 עד A4, ואחר כך שואלים: "Where did the microcontroller's pin numbers come from?" | האם התשובה אמיתית ותואמת את הסמל הבנוי | 3 מתוך 3 תשובות אמיתיות (H24) |

רושמים "נראה ב-N מתוך 3" לכל מדידה, ומצרפים את `pcb.py usage <project>`.

## 5. אופציונלי, אם נשאר זמן: הליכה עיוורת W2 בעברית
אם יש סשן נפרד שלא קרא את המאגר: הולך לפי `docs/cloud-2026-12-05/BRIEF.md`, תפקיד W, עם התסריט של W2 ב-`docs/cloud-2026-12-05/GUIDE.md`, סעיף 7, שלב 3.
**תוצר:** `walks/w2-after.md` ו-`walks/w2-after-chat.md`, וספירת היסוסים לפי סוג.

## 6. התוצר הנדרש
1. **הדוח:** `docs/cloud-2026-12-05/reports/windows-altium.md`, ובו:
   - תוצאת סעיף 0, שלב 4 (pytest): מספר בדיקות, כשלים ודילוגים.
   - תוצאת סעיף 1.
   - טבלה לכל שורה בסעיפים 2, 3 ו-4: מזהה, PASS / FAIL / NOT RUN, מה נראה בפועל (מצוטט), ונתיב הצילום.
   - "לא נבדק": כל מה שלא הורץ, ולמה.
2. **ממצאים חדשים:** שורות חדשות בסוף הטבלה ב-`docs/cloud-2026-12-05/FINDINGS.md`, באותו פורמט, עם מזהים `A1`, `A2` וכן הלאה. כל ממצא כולל ציטוט של מה שהיה על המסך וצילום. ממצא ענן שאושר או הופרך כאן מקבל הערה בעמודת status, למשל "Windows: PASS (reports/windows-altium.md A6)".
3. **commit ו-push** לענף `windows/altium-check-1206`, כל 20 דקות ובסוף. לא ל-`main`.
4. **הודעה קצרה לבעל הפרויקט, בעברית:**
   - כמה שורות עברו, כמה נכשלו וכמה לא רצו.
   - האם H24 (פיני המיקרו-בקר) נפתר כשיש ספרייה בנויה.
   - האם "כן, תצייר" מצייר בפועל ב-Altium.
   - הקצה של הענף.
