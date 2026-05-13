# Tourist_AI
Tourist Planning Guide
# Tourism AI Planner

A Streamlit tourism recommendation app that uses the Groq API with the `llama-3.1-8b-instant` model to recommend:

- Best places to visit
- Best places to stay
- Best places to eat
- A sample itinerary
- Price meters for every recommendation
- Budget-aware travel advice

## Run locally on this PC

This project is set up to use your installed 64-bit Python 3.8 through the Windows Python launcher.

```powershell
cd C:\Users\vraje\Downloads\Tourism_AI
py -3.8-64 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Then open the local URL Streamlit prints, usually `http://localhost:8501`.

## Add your Groq API key locally

For local development, edit the `.env` file:

```env
GROQ_API_KEY=your_groq_api_key_here
```

You can also copy `.env.example` to `.env` if needed. The `.env` file is ignored by Git so your real API key is not uploaded.

For Streamlit Cloud, use app secrets instead:

```toml
GROQ_API_KEY = "your_groq_api_key_here"
```

The app can be previewed without a key by turning on **Preview without API key** in the sidebar.

## Deploy on Streamlit Cloud

1. Push this folder to a GitHub repository.
2. Go to Streamlit Cloud and create a new app.
3. Set the main file path to `app.py`.
4. Add this secret in the Streamlit Cloud app settings:

```toml
GROQ_API_KEY = "your_groq_api_key_here"
```

5. Deploy.

## Notes

The app asks Groq for structured JSON so the UI can render clean recommendation cards and price meters. For best results, enter a specific city or region, such as `Jaipur`, `Goa`, `Manali`, or `Paris`.
