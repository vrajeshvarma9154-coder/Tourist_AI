import json
import os
import re
from html import escape
from pathlib import Path
from typing import Any, Dict, List, Tuple
from urllib.parse import quote_plus

import requests
import streamlit as st
from dotenv import load_dotenv

APP_TITLE = "Tourism AI Planner"
GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
WIKIPEDIA_IMAGE_API_URL = "https://en.wikipedia.org/w/api.php"
DEFAULT_MODEL = "llama-3.1-8b-instant"
CURRENCY_HINT = "Use local currency where possible, and include approximate INR values when useful."
ENV_PATH = Path(__file__).resolve().parent / ".env"

load_dotenv(dotenv_path=ENV_PATH)

st.set_page_config(
    page_title=APP_TITLE,
    page_icon="travel",
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = """
<style>
:root {
    --bg: #f7f7f2;
    --ink: #1f2933;
    --muted: #5d6673;
    --line: #d9ded4;
    --accent: #0f766e;
    --accent-2: #b45309;
    --panel: #ffffff;
}
.stApp {
    background: linear-gradient(180deg, #f7f7f2 0%, #eef4ef 100%);
    color: var(--ink);
}
.hero {
    padding: 1.4rem 0 0.8rem;
    border-bottom: 1px solid var(--line);
    margin-bottom: 1.2rem;
}
.hero h1 {
    font-size: clamp(2.1rem, 4vw, 4.2rem);
    line-height: 1;
    margin: 0 0 .45rem;
    letter-spacing: 0;
}
.hero p {
    max-width: 760px;
    color: var(--muted);
    font-size: 1.05rem;
    margin: 0;
}
.place-card {
    background: var(--panel);
    border: 1px solid var(--line);
    border-radius: 8px;
    overflow: hidden;
    min-height: 210px;
    box-shadow: 0 8px 24px rgba(31, 41, 51, .05);
}
.place-photo {
    width: 100%;
    aspect-ratio: 16 / 9;
    object-fit: cover;
    display: block;
    background: #dce4dc;
}
.place-content {
    padding: 1rem;
}
.place-card h3 {
    font-size: 1.05rem;
    margin: 0 0 .35rem;
}
.tag-row {
    display: flex;
    flex-wrap: wrap;
    gap: .35rem;
    margin: .6rem 0;
}
.tag {
    border: 1px solid var(--line);
    border-radius: 999px;
    padding: .16rem .52rem;
    color: var(--muted);
    font-size: .8rem;
    background: #fafbf8;
}
.price-bar {
    width: 100%;
    height: 10px;
    border-radius: 999px;
    background: #e3e8dd;
    overflow: hidden;
    margin: .45rem 0 .55rem;
}
.price-fill {
    height: 100%;
    border-radius: 999px;
    background: linear-gradient(90deg, #10b981, #f59e0b, #ef4444);
}
.meta {
    color: var(--muted);
    font-size: .9rem;
}
.warning-box {
    border-left: 4px solid var(--accent-2);
    background: #fff8ed;
    padding: .75rem .9rem;
    border-radius: 6px;
}
</style>
"""

st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


def get_secret(name: str) -> str:
    value = os.getenv(name, "").strip()
    try:
        value = value or st.secrets.get(name, "").strip()
    except Exception:
        pass
    return value


def normalize_price_level(value: Any) -> int:
    try:
        number = int(value)
    except Exception:
        number = 3
    return max(1, min(5, number))


def price_label(level: int) -> str:
    labels = {
        1: "Very affordable",
        2: "Budget friendly",
        3: "Moderate",
        4: "Premium",
        5: "Luxury",
    }
    return labels.get(level, "Moderate")


def price_meter_html(level: int) -> str:
    level = normalize_price_level(level)
    width = level * 20
    return f"""
    <div class="price-bar" aria-label="Price level {level} of 5">
        <div class="price-fill" style="width:{width}%"></div>
    </div>
    <div class="meta">{price_label(level)} - {level}/5 price meter</div>
    """


def fallback_image_url(item: Dict[str, Any], location: str) -> str:
    label = f"{item.get('name', 'Travel')} - {location}".strip(" -")
    return (
        "https://placehold.co/900x520/0f766e/ffffff"
        f"?text={quote_plus(label[:70])}"
    )


def generated_travel_image_url(item: Dict[str, Any], location: str, category: str) -> str:
    prompt = (
        f"realistic travel photography of {item.get('name', 'a destination')} "
        f"in {location}, {category}, natural light, detailed, no text"
    )
    return (
        "https://image.pollinations.ai/prompt/"
        f"{quote_plus(prompt)}?width=900&height=520&nologo=true&enhance=true"
    )


@st.cache_data(ttl=60 * 60 * 24)
def wikipedia_image_url(query: str) -> str:
    params = {
        "action": "query",
        "generator": "search",
        "gsrsearch": query,
        "gsrlimit": 3,
        "prop": "pageimages",
        "piprop": "thumbnail",
        "pithumbsize": 900,
        "format": "json",
        "origin": "*",
    }
    try:
        response = requests.get(WIKIPEDIA_IMAGE_API_URL, params=params, timeout=8)
        response.raise_for_status()
        pages = response.json().get("query", {}).get("pages", {})
    except Exception:
        return ""

    for page in pages.values():
        thumbnail = page.get("thumbnail", {})
        source = thumbnail.get("source", "")
        if source.startswith(("http://", "https://")):
            return source
    return ""


def image_url_for(item: Dict[str, Any], location: str, category: str) -> str:
    explicit_url = str(item.get("image_url", "")).strip()
    if explicit_url.startswith(("http://", "https://")):
        return explicit_url

    query = str(item.get("image_search_query", "")).strip()
    if not query:
        query = f"{item.get('name', '')} {location} {category}".strip()

    return (
        wikipedia_image_url(query)
        or generated_travel_image_url(item, location, category)
        or fallback_image_url(item, location)
    )


def extract_json(text: str) -> Dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?", "", cleaned, flags=re.IGNORECASE).strip()
        cleaned = re.sub(r"```$", "", cleaned).strip()

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if match:
            return json.loads(match.group(0))
        raise


def build_prompt(location: str, budget: int, trip_days: int, travel_style: str) -> str:
    return f"""
You are a tourism planning assistant. Recommend options for a traveler visiting: {location}.
Budget: approximately INR {budget:,} total for {trip_days} day(s), excluding flights unless unavoidable.
Travel style: {travel_style}.

Return only valid JSON with this schema:
{{
  "destination_summary": "short practical overview",
  "budget_advice": "specific affordability guidance",
  "best_time_to_visit": "short answer",
  "places_to_visit": [
    {{"name":"", "why":"", "estimated_cost":"", "price_level":1, "best_for":"", "time_needed":"", "image_search_query":""}}
  ],
  "places_to_stay": [
    {{"name":"", "area":"", "why":"", "estimated_cost":"", "price_level":1, "best_for":"", "image_search_query":""}}
  ],
  "places_to_eat": [
    {{"name":"", "cuisine":"", "why":"", "estimated_cost":"", "price_level":1, "best_for":"", "image_search_query":""}}
  ],
  "sample_plan": [
    {{"day":"Day 1", "plan":""}}
  ],
  "money_saving_tips": ["", "", ""]
}}

Rules:
- Give 5 places to visit, 4 stays, and 5 places to eat.
- price_level must be an integer from 1 to 5 where 1 is cheapest and 5 is most expensive.
- image_search_query should be a short photo search phrase like "Hawa Mahal Jaipur" or "Goa beach cafe".
- Prefer options that fit the budget, but include one aspirational option if useful.
- Be honest if the location is broad and choose well-known, traveler-safe areas.
- {CURRENCY_HINT}
""".strip()


def call_groq(location: str, budget: int, trip_days: int, travel_style: str, api_key: str, model: str) -> Dict[str, Any]:
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "temperature": 0.5,
        "response_format": {"type": "json_object"},
        "messages": [
            {
                "role": "system",
                "content": "You return precise tourism recommendations as valid JSON only.",
            },
            {"role": "user", "content": build_prompt(location, budget, trip_days, travel_style)},
        ],
    }
    response = requests.post(GROQ_API_URL, headers=headers, json=payload, timeout=45)
    response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]
    return extract_json(content)


def demo_data(location: str, budget: int, trip_days: int) -> Dict[str, Any]:
    return {
        "destination_summary": f"Add your Groq API key to generate live recommendations for {location}. This preview shows how the planner will look.",
        "budget_advice": f"For INR {budget:,} over {trip_days} day(s), prioritize transit-friendly areas and mix free attractions with one paid experience.",
        "best_time_to_visit": "Generated after API setup.",
        "places_to_visit": [
            {"name": "Historic Center", "why": "Good first stop for landmarks, walking routes, and local context.", "estimated_cost": "Free to low cost", "price_level": 1, "best_for": "Culture", "time_needed": "2-3 hours"},
            {"name": "Main Market", "why": "Useful for food, souvenirs, and everyday local life.", "estimated_cost": "Low to moderate", "price_level": 2, "best_for": "Shopping", "time_needed": "1-2 hours"},
            {"name": "Signature Viewpoint", "why": "Best for photos and a relaxed evening stop.", "estimated_cost": "Low", "price_level": 1, "best_for": "Views", "time_needed": "1 hour"},
        ],
        "places_to_stay": [
            {"name": "Central Budget Hotel", "area": "City center", "why": "Easy access to transit and attractions.", "estimated_cost": "Budget range", "price_level": 2, "best_for": "First-time visitors"},
            {"name": "Comfort Boutique Stay", "area": "Quiet neighborhood", "why": "Better comfort without jumping to luxury pricing.", "estimated_cost": "Moderate", "price_level": 3, "best_for": "Couples"},
        ],
        "places_to_eat": [
            {"name": "Local Breakfast Spot", "cuisine": "Regional", "why": "Affordable way to try local dishes.", "estimated_cost": "Low", "price_level": 1, "best_for": "Breakfast"},
            {"name": "Popular Family Restaurant", "cuisine": "Mixed", "why": "Reliable menu and comfortable seating.", "estimated_cost": "Moderate", "price_level": 3, "best_for": "Dinner"},
        ],
        "sample_plan": [{"day": "Day 1", "plan": "Start with the historic center, eat locally, then visit the main market in the evening."}],
        "money_saving_tips": ["Stay near public transport.", "Book weekday stays when possible.", "Keep one flexible meal per day for street food or casual cafes."],
    }


def card(item: Dict[str, Any], fields: List[Tuple[str, str]], location: str, category: str) -> None:
    level = normalize_price_level(item.get("price_level", 3))
    tags = []
    for label, key in fields:
        value = item.get(key)
        if value:
            tags.append(f'<span class="tag">{escape(label)}: {escape(str(value))}</span>')
    tag_html = f'<div class="tag-row">{"".join(tags)}</div>' if tags else ""
    photo_url = escape(image_url_for(item, location, category), quote=True)
    fallback_url = escape(fallback_image_url(item, location), quote=True)
    title = escape(str(item.get("name", "Recommendation")))
    description = escape(str(item.get("why", item.get("plan", ""))))
    st.markdown(
        f"""
        <div class="place-card">
            <img class="place-photo" src="{photo_url}" alt="{title}" onerror="this.onerror=null;this.src='{fallback_url}';">
            <div class="place-content">
                <h3>{title}</h3>
                <p>{description}</p>
                {tag_html}
                {price_meter_html(level)}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_grid(
    items: List[Dict[str, Any]],
    fields: List[Tuple[str, str]],
    location: str,
    category: str,
    columns: int = 2,
) -> None:
    if not items:
        st.info("No recommendations returned for this section.")
        return
    for start in range(0, len(items), columns):
        cols = st.columns(columns)
        for col, item in zip(cols, items[start : start + columns]):
            with col:
                card(item, fields, location, category)


st.markdown(
    """
    <section class="hero">
        <h1>Tourism AI Planner</h1>
        <p>Enter a destination, budget, and travel style to get places to visit, stays, restaurants, a day plan, and price meters for every recommendation.</p>
    </section>
    """,
    unsafe_allow_html=True,
)

with st.sidebar:
    st.header("Trip details")
    location = st.text_input("Location", placeholder="Example: Goa, Jaipur, Paris")
    budget = st.number_input("Total budget (INR)", min_value=1000, max_value=1000000, value=25000, step=1000)
    trip_days = st.slider("Trip length", min_value=1, max_value=14, value=3)
    travel_style = st.selectbox("Travel style", ["Budget", "Balanced", "Family", "Luxury", "Adventure", "Food focused"])
    model = st.text_input("Groq model", value=DEFAULT_MODEL)
    api_key = get_secret("GROQ_API_KEY")
    use_demo_without_key = st.toggle("Preview without API key", value=not bool(api_key))
    generate = st.button("Generate recommendations", type="primary", use_container_width=True)

if not api_key:
    st.markdown(
        """
        <div class="warning-box">
            Add <strong>GROQ_API_KEY</strong> in .env or Streamlit secrets for live AI recommendations. You can still preview the interface with demo data.
        </div>
        """,
        unsafe_allow_html=True,
    )

if generate:
    if not location.strip():
        st.error("Please enter a location name.")
        st.stop()

    with st.spinner("Building your travel recommendations..."):
        try:
            if api_key and not use_demo_without_key:
                data = call_groq(location.strip(), int(budget), int(trip_days), travel_style, api_key, model.strip())
            else:
                data = demo_data(location.strip(), int(budget), int(trip_days))
        except requests.HTTPError as exc:
            st.error(f"Groq API request failed: {exc.response.status_code} - {exc.response.text[:300]}")
            st.stop()
        except Exception as exc:
            st.error(f"Could not generate recommendations: {exc}")
            st.stop()

    st.subheader(f"Plan for {location.strip()}")
    c1, c2, c3 = st.columns(3)
    c1.metric("Budget", f"INR {int(budget):,}")
    c2.metric("Trip length", f"{trip_days} day(s)")
    c3.metric("Style", travel_style)

    st.write(data.get("destination_summary", ""))
    st.info(data.get("budget_advice", ""))
    st.caption(f"Best time to visit: {data.get('best_time_to_visit', 'Ask again with a more specific location.')}")

    tab_visit, tab_stay, tab_eat, tab_plan = st.tabs(["Places", "Stays", "Food", "Plan"])

    with tab_visit:
        st.subheader("Best places to visit")
        render_grid(
            data.get("places_to_visit", []),
            [("Cost", "estimated_cost"), ("Best for", "best_for"), ("Time", "time_needed")],
            location.strip(),
            "tourist attraction",
        )

    with tab_stay:
        st.subheader("Best places to stay")
        render_grid(
            data.get("places_to_stay", []),
            [("Area", "area"), ("Cost", "estimated_cost"), ("Best for", "best_for")],
            location.strip(),
            "hotel stay",
        )

    with tab_eat:
        st.subheader("Best places to eat")
        render_grid(
            data.get("places_to_eat", []),
            [("Cuisine", "cuisine"), ("Cost", "estimated_cost"), ("Best for", "best_for")],
            location.strip(),
            "restaurant food",
        )

    with tab_plan:
        st.subheader("Sample itinerary")
        for day in data.get("sample_plan", []):
            st.markdown(f"**{day.get('day', 'Day')}**")
            st.write(day.get("plan", ""))
        tips = data.get("money_saving_tips", [])
        if tips:
            st.subheader("Money-saving tips")
            for tip in tips:
                st.write(f"- {tip}")
else:
    st.write("Enter a destination in the sidebar and generate your plan.")
