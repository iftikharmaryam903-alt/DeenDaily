import streamlit as st
import requests
import random
from datetime import datetime, date, timedelta
from zoneinfo import ZoneInfo

# ----------------------------- Page setup -----------------------------
st.set_page_config(page_title="DeenDaily", page_icon="🌙", layout="wide")

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Noto+Nastaliq+Urdu&display=swap');
.stApp { background: linear-gradient(135deg,#fff9fb 0%,#fffdf7 55%,#fff6f1 100%); color:#453b42; }
.block-container { max-width: 1120px; padding-top: 1.5rem; padding-bottom: 3rem; }
.dd-hero { background:linear-gradient(120deg,#f8dfe9,#fff1e6); border:1px solid #f2d9e2; border-radius:24px; padding:28px 30px; margin-bottom:18px; }
.dd-hero h1 { color:#874d68; font-size:2.35rem; margin:0; letter-spacing:-1px; }
.dd-hero p { color:#806a74; font-size:1rem; margin:5px 0 0; }
.dd-card { background:rgba(255,255,255,.88); border:1px solid #f0e4e8; border-radius:20px; padding:20px; margin-bottom:15px; box-shadow:0 5px 18px rgba(126,83,101,.045); }
.dd-card h3 { color:#87556c; margin-top:0; }
.dd-muted { color:#8a7a80; font-size:.9rem; }
.arabic { font-family:'Noto Nastaliq Urdu',serif; font-size:1.75rem; line-height:2.25; direction:rtl; text-align:center; color:#624657; padding:8px 4px; }
.urdu { font-family:'Noto Nastaliq Urdu',serif; direction:rtl; text-align:right; font-size:1.15rem; line-height:2; color:#62515a; }
.stButton>button { border-radius:12px; border:1px solid #e8cbd7; background:#f8e6ed; color:#75475d; font-weight:600; }
.stButton>button:hover { border-color:#d9aebe; background:#f3d9e4; color:#62384d; }
[data-testid="stMetric"] { background:#fff; border:1px solid #f0e4e8; padding:13px; border-radius:15px; }
section[data-testid="stSidebar"] { background:#fff8fa; }
@media(max-width:650px){.dd-hero{padding:21px}.dd-hero h1{font-size:1.8rem}.arabic{font-size:1.45rem}}
</style>
""", unsafe_allow_html=True)

PAK_TZ = ZoneInfo("Asia/Karachi")
now_pak = datetime.now(PAK_TZ)
today = now_pak.date()

# ----------------------------- API helpers -----------------------------
@st.cache_data(ttl=3600, show_spinner=False)
def get_prayer_data(city: str):
    url = "https://api.aladhan.com/v1/timingsByCity"
    response = requests.get(url, params={"city": city, "country": "Pakistan", "method": 1}, timeout=15)
    response.raise_for_status()
    payload = response.json()
    if payload.get("code") != 200:
        raise ValueError("Aladhan did not return prayer-time data.")
    return payload["data"]

@st.cache_data(ttl=86400, show_spinner=False)
def get_ayah(number: int):
    url = f"https://api.alquran.cloud/v1/ayah/{number}/editions/quran-uthmani,ur.jalandhry"
    response = requests.get(url, timeout=15)
    response.raise_for_status()
    payload = response.json()
    if payload.get("code") != 200 or len(payload.get("data", [])) < 2:
        raise ValueError("AlQuran Cloud did not return both Arabic and Urdu editions.")
    return payload["data"]

# ----------------------------- Session state -----------------------------
if "tracker_date" not in st.session_state or st.session_state.tracker_date != str(today):
    st.session_state.tracker_date = str(today)
    st.session_state.prayers = {p: False for p in ["Fajr", "Zuhar", "Asar", "Maghrib", "Isha"]}
    st.session_state.duas_done = {d: False for d in ["Subah ki Dua", "Sham ki Dua", "Sone ki Dua", "Khane ki Dua", "Ghar se nikalne ki Dua"]}
    for prayer_name in st.session_state.prayers:
        st.session_state[f"prayer_{prayer_name}"] = False
    for dua_index in range(5):
        st.session_state[f"dua_{dua_index}"] = False
if "ayah_number" not in st.session_state:
    # Select a daily ayah based on the date; the Next Ayat button advances it.
    st.session_state.ayah_number = (today.toordinal() % 6236) + 1
if "tasbeeh_count" not in st.session_state:
    st.session_state.tasbeeh_count = 0
if "tasbeeh_type" not in st.session_state:
    st.session_state.tasbeeh_type = "SubhanAllah"
if "history" not in st.session_state:
    st.session_state.history = {}

# ----------------------------- Header -----------------------------
st.markdown("""
<div class="dd-hero">
  <h1>🌙 DeenDaily</h1>
  <p>One Ayat. One Dua. Every Day.</p>
</div>
""", unsafe_allow_html=True)

city_options = ["Lahore", "Karachi", "Islamabad", "Rawalpindi", "Peshawar", "Quetta", "Multan", "Faisalabad", "Gujranwala", "Sialkot"]
if "city" not in st.session_state:
    st.session_state.city = "Lahore"
head1, head2, head3 = st.columns([1.2, 1, 1])
with head1:
    st.markdown(f"**📅 {now_pak.strftime('%A, %d %B %Y')}**")
with head2:
    st.selectbox("📍 Prayer-time city", city_options, key="city")
with head3:
    st.caption("Times shown in Pakistan Standard Time")

# ----------------------------- Load API data -----------------------------
prayer_data = None
api_error = None
try:
    prayer_data = get_prayer_data(st.session_state.city)
except Exception as exc:
    api_error = str(exc)

if prayer_data:
    hijri = prayer_data.get("date", {}).get("hijri", {})
    hijri_text = f"{hijri.get('day','')} {hijri.get('month',{}).get('en','')} {hijri.get('year','')} AH"
else:
    hijri_text = "Hijri date unavailable (API connection required)"

st.markdown(f"<div class='dd-card'><span class='dd-muted'>TODAY IN HIJRI CALENDAR</span><h3 style='margin:5px 0 0'>{hijri_text}</h3></div>", unsafe_allow_html=True)

# ----------------------------- Ayat of the day -----------------------------
st.markdown("<div class='dd-card'><h3>📖 Ayat of the Day</h3>", unsafe_allow_html=True)
try:
    ayah_editions = get_ayah(st.session_state.ayah_number)
    arabic_ayah, urdu_ayah = ayah_editions[0], ayah_editions[1]
    ayah_ref = f"Surah {arabic_ayah['surah']['englishName']} ({arabic_ayah['surah']['number']}), Ayah {arabic_ayah['numberInSurah']}"
    st.markdown(f"<div class='arabic'>{arabic_ayah['text']}</div>", unsafe_allow_html=True)
    st.markdown(f"<div class='urdu'>{urdu_ayah['text']}</div>", unsafe_allow_html=True)
    st.caption(ayah_ref + " · Arabic and Urdu text provided by AlQuran Cloud")
    with st.expander("Simple explanation"):
        st.write("اس آیت کا آسان مفہوم اوپر دیے گئے اردو ترجمے سے سمجھیں۔ یہ مختصر وضاحت ترجمے کی یاد دہانی ہے، مستند تفصیلی تفسیر کا متبادل نہیں۔")
except Exception as exc:
    st.error(f"Could not load today's ayah. Check your internet connection and try again. Details: {exc}")
if st.button("Next Ayat ➜"):
    st.session_state.ayah_number = (st.session_state.ayah_number % 6236) + 1
    st.rerun()
st.markdown("</div>", unsafe_allow_html=True)

# ----------------------------- Prayer tracker -----------------------------
st.markdown("<div class='dd-card'><h3>🕌 Namaz Tracker</h3><p class='dd-muted'>Tick each prayer after you have offered it.</p>", unsafe_allow_html=True)
prayer_cols = st.columns(5)
for col, prayer in zip(prayer_cols, st.session_state.prayers):
    with col:
        st.checkbox(prayer, key=f"prayer_{prayer}", value=st.session_state.prayers[prayer])
        st.session_state.prayers[prayer] = st.session_state[f"prayer_{prayer}"]
prayed = sum(st.session_state.prayers.values())
st.progress(prayed / 5, text=f"You prayed {prayed}/5 today")
st.markdown("</div>", unsafe_allow_html=True)

# ----------------------------- Daily duas checklist -----------------------------
st.markdown("<div class='dd-card'><h3>🤲 Daily Duas To-Do List</h3><p class='dd-muted'>Mark a dua after reading it.</p>", unsafe_allow_html=True)
dua_cols = st.columns(2)
for index, dua_name in enumerate(st.session_state.duas_done):
    with dua_cols[index % 2]:
        checked = st.checkbox(dua_name, key=f"dua_{index}", value=st.session_state.duas_done[dua_name])
        st.session_state.duas_done[dua_name] = checked
duas_count = sum(st.session_state.duas_done.values())
st.progress(duas_count / 5, text=f"You completed {duas_count}/5 daily dua reminders")
st.markdown("</div>", unsafe_allow_html=True)

# ----------------------------- Mood dua + recommendation -----------------------------
st.markdown("<div class='dd-card'><h3>💗 Mood Duas</h3>", unsafe_allow_html=True)
mood = st.selectbox("How are you feeling today?", ["Select a mood", "Low / sad / anxious", "Happy / grateful", "Angry", "Scared / worried"])
mood_duas = {
    "Low / sad / anxious": ("Dua for peace", "اللَّهُمَّ إِنِّي أَعُوذُ بِكَ مِنَ الْهَمِّ وَالْحَزَنِ", "اے اللہ! میں فکر اور غم سے تیری پناہ مانگتا/مانگتی ہوں۔", "A well-known supplication seeking Allah's protection from worry and grief."),
    "Happy / grateful": ("Shukr ki Dua", "الْحَمْدُ لِلَّهِ رَبِّ الْعَالَمِينَ", "سب تعریف اللہ ہی کے لیے ہے جو تمام جہانوں کا رب ہے۔", "Say Alhamdulillah and recognise Allah's blessings."),
    "Angry": ("Gussa control karne ki dua", "أَعُوذُ بِاللَّهِ مِنَ الشَّيْطَانِ الرَّجِيمِ", "میں اللہ کی پناہ مانگتا/مانگتی ہوں شیطان مردود سے۔", "When angry, seek Allah's protection and pause before responding."),
    "Scared / worried": ("Hifazat ki Dua", "بِسْمِ اللَّهِ الَّذِي لَا يَضُرُّ مَعَ اسْمِهِ شَيْءٌ فِي الْأَرْضِ وَلَا فِي السَّمَاءِ وَهُوَ السَّمِيعُ الْعَلِيمُ", "اللہ کے نام کے ساتھ، جس کے نام کے ہوتے ہوئے زمین و آسمان کی کوئی چیز نقصان نہیں پہنچا سکتی، اور وہ سننے والا، جاننے والا ہے۔", "A supplication for protection; read it with understanding and trust in Allah.")
}
if mood in mood_duas:
    title, arabic, urdu, note = mood_duas[mood]
    st.markdown(f"**{title}**")
    st.markdown(f"<div class='arabic'>{arabic}</div><div class='urdu'>{urdu}</div>", unsafe_allow_html=True)
    st.caption(note)
    # Simple habit-aware recommendation logic (rule-based, not a trained ML model).
    if prayed <= 2:
        recommendation = "Try a short reminder after your next prayer: read the displayed ayah translation."
    elif duas_count <= 2:
        recommendation = "Your prayer tracker is progressing. Try completing one more daily dua."
    else:
        recommendation = "Your habits look consistent today. Revisit the Ayat of the Day and its translation."
    st.info("DeenDaily suggestion: " + recommendation)
else:
    st.caption("Choose a mood to see a related dua and a small habit-based suggestion.")
st.markdown("</div>", unsafe_allow_html=True)

# ----------------------------- Tasbeeh -----------------------------
st.markdown("<div class='dd-card'><h3>📿 Digital Tasbeeh</h3>", unsafe_allow_html=True)
st.selectbox("Choose your tasbeeh", ["SubhanAllah", "Alhamdulillah", "Allahu Akbar", "Astaghfirullah"], key="tasbeeh_type")
st.markdown(f"<h2 style='text-align:center;color:#87556c;font-size:2.5rem'>{st.session_state.tasbeeh_count}</h2><p style='text-align:center;color:#8a7a80'>{st.session_state.tasbeeh_type}</p>", unsafe_allow_html=True)
count_col, reset_col = st.columns(2)
with count_col:
    if st.button("＋ 1 Count", use_container_width=True):
        st.session_state.tasbeeh_count += 1
        st.rerun()
with reset_col:
    if st.button("↺ Reset", use_container_width=True):
        st.session_state.tasbeeh_count = 0
        st.rerun()
st.markdown("</div>", unsafe_allow_html=True)

# ----------------------------- Prayer times and reminder -----------------------------
st.markdown("<div class='dd-card'><h3>⏰ Prayer Times</h3>", unsafe_allow_html=True)
if prayer_data:
    timings = prayer_data.get("timings", {})
    prayer_keys = ["Fajr", "Dhuhr", "Asr", "Maghrib", "Isha"]
    display_names = {"Fajr":"Fajr", "Dhuhr":"Zuhar", "Asr":"Asar", "Maghrib":"Maghrib", "Isha":"Isha"}
    time_cols = st.columns(5)
    for col, key in zip(time_cols, prayer_keys):
        raw_time = timings.get(key, "--")
        with col:
            st.metric(display_names[key], raw_time.split(" ")[0])
    st.caption(f"Calculation method: Aladhan method 1 (University of Islamic Sciences, Karachi). Confirm local timings with your mosque if needed.")
    # Determine the next prayer from API times using Pakistan local time.
    upcoming = []
    for key in prayer_keys:
        value = timings.get(key, "")[:5]
        try:
            prayer_dt = datetime.strptime(value, "%H:%M").replace(year=today.year, month=today.month, day=today.day, tzinfo=PAK_TZ)
            if prayer_dt >= now_pak:
                upcoming.append((prayer_dt, display_names[key]))
        except ValueError:
            pass
    if upcoming:
        next_dt, next_name = min(upcoming)
        minutes_left = int((next_dt - now_pak).total_seconds() // 60)
        if minutes_left <= 15:
            st.info(f"🔔 It's time for {next_name} prayer — scheduled at {next_dt.strftime('%I:%M %p')}.")
        else:
            st.info(f"🔔 Next prayer: {next_name} at {next_dt.strftime('%I:%M %p')} (in about {minutes_left} minutes).")
    else:
        st.info("All listed prayers for today have passed. Check tomorrow's Fajr time when the date changes.")
else:
    st.warning("Prayer times could not be loaded. Check your internet connection and refresh the app.")
    if api_error:
        st.caption(f"API detail: {api_error}")
st.markdown("</div>", unsafe_allow_html=True)

# ----------------------------- Weekly habit chart -----------------------------
# This lightweight demo stores history in Streamlit session state; it is not a permanent account database.
st.session_state.history[str(today)] = {
    "prayers": int(prayed),
    "duas": int(duas_count),
    "complete": bool(prayed == 5 and duas_count == 5)
}
week_dates = [today - timedelta(days=i) for i in range(6, -1, -1)]
chart_rows = []
for day in week_dates:
    record = st.session_state.history.get(str(day), {"prayers": 0, "duas": 0})
    chart_rows.append({"Day": day.strftime("%a"), "Prayers (out of 5)": record["prayers"], "Duas (out of 5)": record["duas"]})

st.markdown("<div class='dd-card'><h3>🌷 Weekly Habit Progress</h3><p class='dd-muted'>A simple view of prayer and dua check-ins for the last 7 days.</p>", unsafe_allow_html=True)
week_history = [st.session_state.history.get(str(day), {"prayers": 0, "duas": 0}) for day in week_dates]
metric_a, metric_b = st.columns(2)
with metric_a:
    st.metric("Days with prayers logged", sum(1 for item in week_history if item["prayers"] > 0))
with metric_b:
    st.metric("Days with duas logged", sum(1 for item in week_history if item["duas"] > 0))
st.bar_chart(chart_rows, x="Day", y=["Prayers (out of 5)", "Duas (out of 5)"])
st.caption("Streak and history are kept in the current app session. Add a database later if you want progress saved between visits.")
st.markdown("</div>", unsafe_allow_html=True)

st.markdown("<p style='text-align:center;color:#9a8790;font-size:.85rem'>Made with care · DeenDaily · May your day be filled with barakah 🤍</p>", unsafe_allow_html=True)
