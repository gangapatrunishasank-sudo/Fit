# FitQuest AI

A Streamlit-based AI fitness platform with authentication, gamification, workout tracking, challenges, progress analytics, leaderboard, safety guidance, and computer-vision workout support.

## Run in PyCharm

1. Open this folder in PyCharm.
2. Create/select a Python 3.11 virtual environment.
3. Open the PyCharm Terminal.
4. Install dependencies:

```bash
pip install -r requirements.txt
```

5. Start the app:

```bash
streamlit run main.py
```

6. Open the local URL shown by Streamlit.

## Important architecture note

The current project keeps its user/workout data in SQLite for local development. Before production deployment, migrate persistence to a hosted PostgreSQL service such as Supabase so data survives Render restarts/redeployments.

## Render

The included `render.yaml` starts Streamlit on Render's `$PORT`.

For production, connect the GitHub repository to Render and deploy the Python web service. Keep secrets out of Git and configure them as Render environment variables/secrets.
