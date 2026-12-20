import streamlit as st
import requests
import sqlite3
from datetime import datetime, date, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
import pandas as pd
import html
import os
from streamlit_autorefresh import st_autorefresh

st.set_page_config(page_title="DeenDaily", page_icon="🌙", layout="wide", initial_sidebar_state="expanded")
TZ = ZoneInfo("Asia/Karachi")
DB_PATH = Path(__file__).with_name("deendaily.db")
ALADHAN_URL = "https://api.aladhan.com/v1/timingsByCity"
QURAN_API = "https://api.alquran.cloud/v1"

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Noto+Naskh+Arabic:wght@400;500;600;700&display=swap');
:root{--rose:#c87998;--rose-dark:#8e526c;--rose-soft:#f8e8ee;--cream:#fffaf4;--ink:#55434c;--gold:#b58b45}
html,body,[class*="css"]{font-family:'DM Sans',sans-serif}
.stApp{background:linear-gradient(180deg,#fffaf4 0%,#fbf4f6 52%,#fffaf4 100%);color:#55434c}
section[data-testid="stSidebar"]{background:linear-gradient(180deg,#f7e5ec 0%,#fff4f0 100%);border-right:1px solid #eed8e1}
section[data-testid="stSidebar"] *{color:#684b59!important}
section[data-testid="stSidebar"] [data-testid="stRadio"] label{border-radius:10px;padding:7px 10px}
section[data-testid="stSidebar"] [data-testid="stRadio"] label:hover{background:#f2dce5}
h1,h2,h3{color:#805269}
.dd-hero{background:linear-gradient(120deg,#f2dce5,#f9e9df);color:#684b59;padding:28px;border:1px solid #efd8e1;border-radius:22px;margin-bottom:18px}
.dd-hero h1{color:#805269!important;margin:0;font-size:2.2rem}.dd-hero p{color:#8e6879;margin:6px 0 0}
.dd-card{background:#fffdfb;border:1px solid #f0e1e4;border-radius:18px;padding:18px 20px;margin:8px 0 14px;box-shadow:0 4px 16px rgba(145,91,113,.055)}
.dd-kicker{color:#b18a49;font-size:.78rem;font-weight:700;letter-spacing:.09em;text-transform:uppercase}
.dd-arabic{font-family:'Noto Naskh Arabic',serif;font-size:1.8rem;line-height:2;text-align:right;color:#805269;direction:rtl}
.dd-translation{color:#65545c;font-size:1rem;line-height:1.7}.dd-gold{color:#a77d35;font-weight:700}
div.stButton>button{border-radius:12px;border:1px solid #d9a5b8;background:#c87998;color:white;font-weight:600}
div.stButton>button:hover{background:#ad6885;color:white;border-color:#b58b45}
div[data-testid="stMetric"]{background:#fffdfb;border:1px solid #f0e1e4;padding:14px;border-radius:16px}
.stProgress>div>div>div>div{background-color:#c87998}
div[data-testid="stExpander"]{background:#fffdfb;border:1px solid #f0e1e4;border-radius:14px}
footer{visibility:hidden}
@media(max-width:700px){.dd-hero{padding:20px}.dd-hero h1{font-size:1.7rem}.dd-arabic{font-size:1.5rem}}
</style>
""", unsafe_allow_html=True)

# Persistent local SQLite check-ins (survive refreshes on the same app instance).
def db():
    con=sqlite3.connect(DB_PATH,check_same_thread=False)
    con.execute("CREATE TABLE IF NOT EXISTS prayer_log(day TEXT, prayer TEXT, done INTEGER, PRIMARY KEY(day,prayer))")
    con.execute("CREATE TABLE IF NOT EXISTS habit_log(day TEXT, habit TEXT, done INTEGER, PRIMARY KEY(day,habit))")
    con.commit(); return con
conn=db()
def get_done(table,day_key,item):
    col="prayer" if table=="prayer_log" else "habit"
    row=conn.execute(f"SELECT done FROM {table} WHERE day=? AND {col}=?",(day_key,item)).fetchone()
    return bool(row[0]) if row else False
def set_done(table,day_key,item,value):
    col="prayer" if table=="prayer_log" else "habit"
    conn.execute(f"INSERT INTO {table}(day,{col},done) VALUES(?,?,?) ON CONFLICT(day,{col}) DO UPDATE SET done=excluded.done",(day_key,item,int(value)))
    conn.commit()
def count_done(table,day_key):
    return conn.execute(f"SELECT COUNT(*) FROM {table} WHERE day=? AND done=1",(day_key,)).fetchone()[0]
def api_get(url,params=None):
    r=requests.get(url,params=params,timeout=20,headers={"User-Agent":"DeenDaily/1.0"})
    r.raise_for_status(); payload=r.json()
    if payload.get("code",200) not in (200,201): raise ValueError(payload.get("status","API error"))
    return payload.get("data",payload)
def cached_prayer(city,day_key):
    return get_prayer_data(city)
@st.cache_data(ttl=900, show_spinner=False)
def get_prayer_data(city):
    data=api_get(ALADHAN_URL,{"city":city,"country":"Pakistan","method":1})
    return data["timings"],data["date"]["hijri"]
def hijri_string(h): return f"{h.get('day','')} {h.get('month',{}).get('en','')} {h.get('year','')} AH"
def arabic(text): return f'<div class="dd-arabic">{text}</div>'
def show_header(title,subtitle="A gentle daily companion for your Deen."):
    st.markdown(f'<div class="dd-hero"><h1>{html.escape(title)}</h1><p>{html.escape(subtitle)}</p></div>',unsafe_allow_html=True)

# Groq GenAI configuration. Keep the API key in Streamlit Secrets or an environment variable.
GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_GROQ_MODEL = "openai/gpt-oss-20b"

ISLAMIC_ASSISTANT_PROMPT = """You are DeenDaily AI Assistant, an educational helper for general Islamic learning.
Answer respectfully, clearly, and in simple language. Be kind and avoid judgmental language.

Accuracy and safety rules:
- Do not invent Quran verses, Hadith wording, references, scholarly opinions, or Arabic quotations.
- If you are not sure about a reference or ruling, say so clearly rather than guessing.
- Distinguish a general explanation from a formal religious ruling (fatwa). Do not present yourself as a scholar or mufti.
- For personal, complex, or disputed religious rulings, recommend asking a qualified, trusted local scholar.
- When explaining Quran or Hadith, identify the source only when you are confident it is correct. Otherwise explain that the reference needs verification.
- Do not claim that an AI-generated answer is a substitute for the Quran, Sunnah, or qualified scholarship.
- If a question is outside Islamic education, answer briefly if appropriate and keep the conversation respectful.
- Prefer concise answers with headings or bullets when they improve clarity.
"""

def get_groq_settings():
    """Read secrets without ever displaying the API key."""
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    model = os.getenv("GROQ_MODEL", DEFAULT_GROQ_MODEL).strip() or DEFAULT_GROQ_MODEL
    try:
        api_key = api_key or str(st.secrets.get("GROQ_API_KEY", "")).strip()
        model = str(st.secrets.get("GROQ_MODEL", model)).strip() or model
    except Exception:
        # Streamlit raises an exception when no secrets file is configured.
        pass
    return api_key, model

def ask_groq(messages, api_key, model):
    """Send the conversation to Groq's OpenAI-compatible chat completions API."""
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": [{"role": "system", "content": ISLAMIC_ASSISTANT_PROMPT}] + messages[-12:],
        "reasoning_effort": "low",
        "max_completion_tokens": 900,
    }
    response = requests.post(GROQ_CHAT_URL, headers=headers, json=payload, timeout=45)
    if response.status_code == 401:
        raise ValueError("Groq rejected the API key. Check that GROQ_API_KEY is correct.")
    if response.status_code == 429:
        raise ValueError("Groq rate limit reached. Please wait a little and try again.")
    response.raise_for_status()
    result = response.json()
    answer = result["choices"][0]["message"]["content"].strip()
    if not answer:
        raise ValueError("The AI returned an empty answer. Please try asking in a different way.")
    return answer

PRAYERS=["Fajr","Dhuhr","Asr","Maghrib","Isha"]
HABITS=["Read Quran","Drink Water","Help Parents","No Lying"]
CITIES=["Lahore","Karachi","Islamabad","Rawalpindi","Peshawar","Quetta","Multan","Faisalabad","Gujranwala","Sialkot","Hyderabad","Bahawalpur","Lala Musa","Gujrat"]
today=datetime.now(TZ).date(); today_key=today.isoformat(); now=datetime.now(TZ)

with st.sidebar:
    st.markdown("## 🌙 DeenDaily")
    st.caption("A little closer to Allah, every day.")
    page=st.radio("NAVIGATION",["🏡 Home","🕌 Prayer Times","☑️ Namaz Tracker","📚 Daily Duas Library","📿 Digital Tasbeeh","🌱 Habit Tracker","📖 Quran Recitation","🤖 AI Assistant"])
    st.markdown("---")
    city=st.selectbox("📍 Prayer-time city",CITIES,index=CITIES.index("Lahore"))
    st.caption("Prayer times are retrieved from Aladhan.")
    st.markdown("---")
    st.caption("May your day be filled with barakah. ✨")

if page=="🏡 Home":
    show_header("DeenDaily","One Ayat. One Dua. Every Day.")
    try:
        timings,hijri=get_prayer_data(city); hijri_text=hijri_string(hijri)
    except Exception: hijri_text="Hijri date temporarily unavailable"
    a,b=st.columns(2)
    with a: st.markdown(f'<div class="dd-card"><div class="dd-kicker">Today</div><h3>{today.strftime("%A, %d %B %Y")}</h3><div>{html.escape(hijri_text)}</div></div>',unsafe_allow_html=True)
    with b: st.markdown('<div class="dd-card"><div class="dd-kicker">Daily intention</div><h3>بِسْمِ اللَّهِ</h3><div>Begin with the name of Allah.</div></div>',unsafe_allow_html=True)
    st.subheader("✨ Ayat of the Day")
    daily_refs=[2,3,21,152,286,255,1]; ayah_number=daily_refs[today.toordinal()%len(daily_refs)]
    try:
        ar=api_get(f"{QURAN_API}/ayah/{ayah_number}/quran-uthmani")
        ur=api_get(f"{QURAN_API}/ayah/{ayah_number}/ur.jalandhry")
        st.markdown('<div class="dd-card">',unsafe_allow_html=True)
        st.markdown(f'<div class="dd-kicker">Surah {html.escape(ar["surah"]["englishName"])} · Ayah {ayah_number}</div>',unsafe_allow_html=True)
        st.markdown(arabic(ar["text"]),unsafe_allow_html=True)
        st.markdown(f'<p class="dd-translation">{html.escape(ur["text"])}</p>',unsafe_allow_html=True)
        st.markdown('</div>',unsafe_allow_html=True)
    except Exception: st.warning("The Quran API could not be reached. Check your internet connection and refresh. No verse has been invented.")
    st.subheader("🌿 Hadith of the Day")
    st.markdown('''<div class="dd-card"><div class="dd-kicker">Sahih al-Bukhari · Hadith 6464</div><div class="dd-arabic">أَحَبُّ الْأَعْمَالِ إِلَى اللَّهِ أَدْوَمُهَا وَإِنْ قَلَّ</div><p class="dd-translation">The most beloved deeds to Allah are those that are consistent, even if they are few.</p><small>— Meaning of the narration; wording may vary by translation.</small></div>''',unsafe_allow_html=True)
    st.subheader("Today's worship snapshot")
    x,y=st.columns(2); x.metric("Prayers checked",f"{count_done('prayer_log',today_key)}/5"); y.metric("Habits completed",f"{count_done('habit_log',today_key)}/4")

elif page=="🕌 Prayer Times":
    st_autorefresh(interval=1000, key="prayer_countdown_refresh")
    show_header("Prayer Times",f"Daily salah timings for {city}, Pakistan")
    try:
        timings,hijri=get_prayer_data(city)
        st.markdown(f'<div class="dd-card"><div class="dd-kicker">Hijri date</div><h3>{html.escape(hijri_string(hijri))}</h3><span>{today.strftime("%d %B %Y")}</span></div>',unsafe_allow_html=True)
        keys=["Fajr","Dhuhr","Asr","Maghrib","Isha"]
        tm={n:str(timings[k]).split()[0] for n,k in zip(PRAYERS,keys)}
        parsed={n:datetime.strptime(t,"%H:%M").replace(year=today.year,month=today.month,day=today.day,tzinfo=TZ) for n,t in tm.items()}
        future=[(n,d) for n,d in parsed.items() if d>now]
        if future: next_name,next_dt=min(future,key=lambda z:z[1])
        else: next_name,next_dt="Fajr",parsed["Fajr"]+timedelta(days=1)
        seconds=max(0,int((next_dt-now).total_seconds())); hh,rem=divmod(seconds,3600); mm,ss=divmod(rem,60)
        next_label=tm[next_name] if next_dt.date()==today else "Tomorrow · "+tm[next_name]
        st.markdown(f'<div class="dd-card"><div class="dd-kicker">Next prayer</div><h2>{next_name}</h2><h3 class="dd-gold">{next_label}</h3><p>Time remaining: {hh:02d}:{mm:02d}:{ss:02d}</p></div>',unsafe_allow_html=True)
        active=next((n for n,d in parsed.items() if timedelta(0)<=now-d<timedelta(minutes=15)),None)
        if active: st.error(f"🕌 It is time for {active} prayer. May Allah accept your salah.")
        else: st.success(f"Next prayer: {next_name} at {next_label}.")
        cols=st.columns(5)
        for col,name in zip(cols,PRAYERS):
            with col: st.markdown(f'<div class="dd-card" style="text-align:center"><div class="dd-kicker">{name}</div><h3>{tm[name]}</h3></div>',unsafe_allow_html=True)
        st.caption("Timings supplied by Aladhan (calculation method 1). Local mosque timings may differ.")
    except Exception as e:
        st.error(f"Could not load prayer times for {city}. Check your internet connection and try again.")
        st.caption(f"Technical detail: {e}")

elif page=="☑️ Namaz Tracker":
    show_header("Namaz Tracker","Mark each salah after you have prayed.")
    st.markdown(f"**{today.strftime('%A, %d %B %Y')}**")
    for prayer in PRAYERS:
        current=get_done("prayer_log",today_key,prayer)
        value=st.checkbox(prayer,value=current,key=f"prayer_{today_key}_{prayer}")
        if value!=current: set_done("prayer_log",today_key,prayer,value)
    done=count_done("prayer_log",today_key); st.progress(done/5,text=f"You prayed {done}/5 today")
    st.subheader("Your last 7 days")
    data=[{"Day":(today-timedelta(days=i)).strftime("%a %d"),"Prayers":count_done("prayer_log",(today-timedelta(days=i)).isoformat())} for i in range(6,-1,-1)]
    st.bar_chart(pd.DataFrame(data).set_index("Day"),y="Prayers",color="#c49a42")
    st.caption("Check-ins are stored in SQLite and survive refreshes on the same app instance. Streamlit Cloud local files may reset after app restarts.")

elif page=="📚 Daily Duas Library":
    show_header("Daily Duas Library","A collection of familiar daily supplications.")
    duas=[
    ("Before Eating","بِسْمِ اللَّهِ","In the name of Allah.","Sunan Abi Dawud 3767"),
    ("After Eating","الْحَمْدُ لِلَّهِ الَّذِي أَطْعَمَنِي هَذَا وَرَزَقَنِيهِ مِنْ غَيْرِ حَوْلٍ مِنِّي وَلَا قُوَّةٍ","All praise is for Allah who fed me this and provided it for me without any power or strength from me.","Jami at-Tirmidhi 3458"),
    ("Before Sleeping","بِاسْمِكَ اللَّهُمَّ أَمُوتُ وَأَحْيَا","In Your name, O Allah, I die and I live.","Sahih al-Bukhari 6324"),
    ("After Waking Up","الْحَمْدُ لِلَّهِ الَّذِي أَحْيَانَا بَعْدَ مَا أَمَاتَنَا وَإِلَيْهِ النُّشُورُ","All praise is for Allah who gave us life after causing us to die, and to Him is the resurrection.","Sahih al-Bukhari 6312"),
    ("Entering Home","بِسْمِ اللَّهِ وَلَجْنَا، وَبِسْمِ اللَّهِ خَرَجْنَا، وَعَلَى اللَّهِ رَبِّنَا تَوَكَّلْنَا","In the name of Allah we enter, in the name of Allah we leave, and upon our Lord we rely.","Sunan Abi Dawud 5096"),
    ("Leaving Home","بِسْمِ اللَّهِ، تَوَكَّلْتُ عَلَى اللَّهِ، وَلَا حَوْلَ وَلَا قُوَّةَ إِلَّا بِاللَّهِ","In the name of Allah; I place my trust in Allah. There is no might or power except through Allah.","Jami at-Tirmidhi 3426"),
    ("For Anxiety / Stress","اللَّهُمَّ إِنِّي أَعُوذُ بِكَ مِنَ الْهَمِّ وَالْحَزَنِ","O Allah, I seek refuge in You from anxiety and sorrow.","Sahih al-Bukhari 6369 (opening of a longer supplication)"),
    ("For Happiness / Shukr","الْحَمْدُ لِلَّهِ رَبِّ الْعَالَمِينَ","All praise belongs to Allah, Lord of all worlds.","Quran 1:2")]
    for title,ar,meaning,source in duas:
        with st.expander(title):
            st.markdown(arabic(ar),unsafe_allow_html=True); st.markdown(f'<p class="dd-translation">{html.escape(meaning)}</p>',unsafe_allow_html=True); st.caption("Reference: "+source)
    st.info("Translations are concise meanings. Verify wording and context with a trusted scholar or reliable hadith collection.")

elif page=="📿 Digital Tasbeeh":
    show_header("Digital Tasbeeh","Remember Allah with every count.")
    dhikr=st.selectbox("Choose your dhikr",["SubhanAllah","Alhamdulillah","Allahu Akbar"]); key="tasbeeh_"+dhikr
    if key not in st.session_state: st.session_state[key]=0
    count=st.session_state[key]
    st.markdown(f'<div class="dd-card" style="text-align:center"><div class="dd-kicker">{dhikr}</div><div style="font-size:4rem;font-weight:700;color:#174d38">{count}</div><div>Target: 100</div></div>',unsafe_allow_html=True)
    st.progress(min(count,100)/100,text=f"{min(count,100)} / 100")
    left,right=st.columns(2)
    with left:
        if st.button("+1  Count",use_container_width=True): st.session_state[key]+=1; st.rerun()
    with right:
        if st.button("Reset",use_container_width=True): st.session_state[key]=0; st.rerun()
    if count>=100: st.success("Alhamdulillah! You reached your target.")

elif page=="🌱 Habit Tracker":
    show_header("Habit Tracker","Small good habits, repeated with sincerity.")
    st.markdown(f"**Today's habits · {today.strftime('%d %B %Y')}**")
    for habit in HABITS:
        current=get_done("habit_log",today_key,habit); value=st.checkbox(habit,value=current,key=f"habit_{today_key}_{habit}")
        if value!=current: set_done("habit_log",today_key,habit,value)
    done=count_done("habit_log",today_key); st.progress(done/4,text=f"{done}/4 habits completed today")
    st.subheader("Weekly habit progress")
    data=[{"Day":(today-timedelta(days=i)).strftime("%a %d"),"Habits":count_done("habit_log",(today-timedelta(days=i)).isoformat())} for i in range(6,-1,-1)]
    st.bar_chart(pd.DataFrame(data).set_index("Day"),y="Habits",color="#c49a42")

elif page=="📖 Quran Recitation":
    show_header("Quran Recitation","Choose a Surah, read the Arabic, and listen.")
    surahs={"Al-Fatiha":1,"Ya-Sin":36,"Ar-Rahman":55,"Al-Mulk":67,"Al-Kahf":18}
    selected=st.selectbox("Select Surah",list(surahs)); surah_no=surahs[selected]
    if st.button("Load Surah",type="primary"): st.session_state["loaded_surah"]=surah_no
    if st.session_state.get("loaded_surah")==surah_no or "loaded_surah" not in st.session_state:
        try:
            with st.spinner("Loading Surah from Quran API..."):
                ar_data=api_get(f"{QURAN_API}/surah/{surah_no}/quran-uthmani")
            # api_get() unwraps the top-level API "data" object.
            # The Surah text response contains its number and complete ayah list.
            surah_number=ar_data["number"]
            ayahs=ar_data["ayahs"]
            st.markdown(f'<div class="dd-card"><div class="dd-kicker">{html.escape(ar_data["englishName"])} · {html.escape(ar_data["englishNameTranslation"])}</div><h3>{len(ayahs)} Ayahs · Surah {surah_number}</h3><div class="dd-arabic">{html.escape(ar_data["name"])}</div></div>',unsafe_allow_html=True)

            # Use the CDN's single full-Surah MP3, not the per-ayah audio URLs.
            st.subheader("Listen to the complete Surah")
            full_surah_audio=f"https://cdn.islamic.network/quran/audio-surah/128/ar.alafasy/{surah_no}.mp3"
            st.audio(full_surah_audio,format="audio/mpeg")

            st.subheader("Read Arabic")
            for ayah in ayahs:
                st.markdown(f'<div class="dd-card"><div class="dd-kicker">Ayah {ayah["numberInSurah"]}</div><div class="dd-arabic">{html.escape(ayah["text"])}</div></div>',unsafe_allow_html=True)
        except Exception as e:
            st.error("Could not load this Surah from AlQuran Cloud. Check your internet connection and try again."); st.caption(f"Technical detail: {e}")


elif page=="🤖 AI Assistant":
    show_header("DeenDaily AI Assistant","Ask general Islamic learning questions in simple language.")
    st.markdown('<div class="dd-card"><div class="dd-kicker">Your learning companion</div><p class="dd-translation">Ask about Islamic concepts, the meaning of familiar duas, or ideas for building a consistent worship routine. For religious rulings, consult a qualified scholar.</p></div>',unsafe_allow_html=True)

    api_key, groq_model = get_groq_settings()
    if not api_key:
        st.warning("The Groq API key has not been configured yet.")
        st.markdown("**Set it securely before using the assistant:**")
        st.markdown("1. In your project folder, create a folder named `.streamlit` if it does not exist.")
        st.markdown("2. Inside it, create a file named `secrets.toml`.")
        st.markdown("3. Add the following line (replace the example with your own Groq API key):")
        st.code('GROQ_API_KEY = "paste_your_groq_api_key_here"\nGROQ_MODEL = "openai/gpt-oss-20b"',language="toml")
        st.info("Never paste your API key into app.py, screenshots, or a public GitHub repository. Add secrets.toml to .gitignore.")
    else:
        if "deen_daily_chat" not in st.session_state:
            st.session_state.deen_daily_chat = []

        top_left, top_right = st.columns([4,1])
        with top_left:
            st.caption(f"AI model: {groq_model}")
        with top_right:
            if st.button("Clear chat",use_container_width=True):
                st.session_state.deen_daily_chat = []
                st.rerun()

        for message in st.session_state.deen_daily_chat:
            with st.chat_message(message["role"]):
                st.markdown(message["content"])

        question = st.chat_input("Ask a question about Islam...")
        if question:
            question = question.strip()
            if not question:
                st.warning("Please type a question first.")
            elif len(question) > 1000:
                st.warning("Please keep your question under 1,000 characters.")
            else:
                st.session_state.deen_daily_chat.append({"role":"user","content":question})
                with st.chat_message("user"):
                    st.markdown(question)
                with st.chat_message("assistant"):
                    with st.spinner("Preparing a helpful answer..."):
                        try:
                            answer = ask_groq(st.session_state.deen_daily_chat,api_key,groq_model)
                            st.markdown(answer)
                            st.session_state.deen_daily_chat.append({"role":"assistant","content":answer})
                        except requests.exceptions.Timeout:
                            st.error("Groq took too long to respond. Please try again.")
                        except requests.exceptions.ConnectionError:
                            st.error("Could not connect to Groq. Check your internet connection and try again.")
                        except ValueError as e:
                            st.error(str(e))
                        except requests.exceptions.HTTPError as e:
                            st.error("Groq returned an API error. Check your model name and API account, then try again.")
                            st.caption(f"Technical detail: {e}")
                        except (KeyError, IndexError, TypeError):
                            st.error("Groq returned an unexpected response. Please try again.")
                        except Exception as e:
                            st.error("Something went wrong while contacting the AI service.")
                            st.caption(f"Technical detail: {e}")

    st.caption("AI-generated responses can be inaccurate. Verify Quran and Hadith references, and ask a qualified scholar about religious rulings.")

st.markdown("---")
st.markdown("<p style='text-align:center;color:#718174;font-size:.85rem'>DeenDaily · One Ayat. One Dua. Every Day. 🌙</p>",unsafe_allow_html=True)
