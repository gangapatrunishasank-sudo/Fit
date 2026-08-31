import textwrap

import streamlit as st

from utils.database import initialize_database
from utils.auth import (
    initialize_auth,
    is_logged_in,
    login_user,
    register_user,
    logout_user,
    get_current_user,
)
from utils.ui import apply_fitquest_theme, brand, kpi


# ============================================================
# PAGE CONFIGURATION
# ============================================================

st.set_page_config(
    page_title="FitQuest AI",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)


# ============================================================
# SYSTEM INITIALIZATION
# ============================================================

initialize_database()
initialize_auth()
apply_fitquest_theme()


# ============================================================
# HTML HELPER
# ============================================================


def html(markup: str) -> str:
    """Remove Python indentation before sending HTML to Streamlit."""
    return textwrap.dedent(markup).strip()


def user_value(user, key, default=0):
    """Safely read a user field."""
    if not user:
        return default
    value = user.get(key, default)
    return default if value is None else value


def feature_card(icon, title, description):
    """Render a feature card."""
    st.markdown(
        html(
            f"""
            <div class="fq-card fq-feature-card">
                <div class="fq-feature-icon">{icon}</div>
                <div class="fq-card-title">{title}</div>
                <div class="fq-muted">{description}</div>
            </div>
            """
        ),
        unsafe_allow_html=True,
    )


def render_auth_page():
    """Render the public FitQuest landing page and authentication UI."""

    brand()

    st.markdown(
        html(
            """
            <section class="fq-hero">
                <div class="fq-eyebrow">AI FITNESS OPERATING SYSTEM</div>
                <div class="fq-hero-title">
                    Train smarter.<br>
                    <span class="fq-gradient">Level up.</span>
                </div>
                <div class="fq-lead">
                    FitQuest AI turns real movement into measurable progress
                    using computer vision, exercise validation and game-style
                    progression.
                </div>
                <div class="fq-hero-pills">
                    <span class="fq-pill">COMPUTER VISION</span>
                    <span class="fq-pill">REAL-TIME FORM</span>
                    <span class="fq-pill">XP GAMIFICATION</span>
                </div>
            </section>
            """
        ),
        unsafe_allow_html=True,
    )

    st.markdown('<div class="fq-space-lg"></div>', unsafe_allow_html=True)

    col1, col2, col3 = st.columns(3)

    with col1:
        feature_card(
            "🤖",
            "AI Motion Engine",
            "Use camera-based pose detection to recognize exercises and validate movement.",
        )

    with col2:
        feature_card(
            "⚡",
            "Earn Real XP",
            "Valid exercise repetitions increase your XP, level and daily progress.",
        )

    with col3:
        feature_card(
            "🏆",
            "Compete & Improve",
            "Complete challenges, maintain your streak and climb the leaderboard.",
        )

    st.markdown('<div class="fq-space-lg"></div>', unsafe_allow_html=True)

    st.markdown(
        html(
            """
            <div class="fq-auth-header">
                <div class="fq-eyebrow">START YOUR QUEST</div>
                <div class="fq-login-title">Enter the arena</div>
                <div class="fq-login-copy">
                    Create your player profile or continue your existing journey.
                </div>
            </div>
            """
        ),
        unsafe_allow_html=True,
    )

    login_tab, signup_tab = st.tabs(["🔐 Login", "✨ Create account"])

    with login_tab:
        username = st.text_input(
            "Username",
            placeholder="Enter your username",
            key="login_username",
        )
        password = st.text_input(
            "Password",
            type="password",
            placeholder="Enter your password",
            key="login_password",
        )

        if st.button(
            "Enter FitQuest →",
            type="primary",
            use_container_width=True,
            key="login_button",
        ):
            if not username.strip():
                st.warning("Please enter your username.")
            elif not password:
                st.warning("Please enter your password.")
            else:
                success, message = login_user(username, password)
                if success:
                    st.success(message)
                    st.rerun()
                else:
                    st.error(message)

    with signup_tab:
        username = st.text_input(
            "Choose username",
            placeholder="3–30 characters",
            key="signup_username",
        )
        password = st.text_input(
            "Create password",
            type="password",
            placeholder="At least 6 characters",
            key="signup_password",
        )
        confirm = st.text_input(
            "Confirm password",
            type="password",
            placeholder="Repeat your password",
            key="signup_confirm_password",
        )

        if st.button(
            "Create my quest →",
            type="primary",
            use_container_width=True,
            key="signup_button",
        ):
            if not username.strip():
                st.warning("Please choose a username.")
            elif not password:
                st.warning("Please create a password.")
            elif not confirm:
                st.warning("Please confirm your password.")
            else:
                success, result = register_user(username, password, confirm)
                if success:
                    st.success(result["message"])
                    st.info("Account created. Open the Login tab to enter FitQuest.")
                else:
                    st.error(result)

    st.markdown('<div class="fq-space-lg"></div>', unsafe_allow_html=True)

    st.markdown(
        html(
            """
            <div class="fq-tech-strip">
                <div class="fq-tech-title">Built as a real software product</div>
                <div class="fq-tech-list">
                    Python · Streamlit · MediaPipe · Computer Vision · SQLite · Gamification
                </div>
            </div>
            <div class="fq-footer">
                FITQUEST AI · TRAIN SMART · STAY CONSISTENT · LEVEL UP
            </div>
            """
        ),
        unsafe_allow_html=True,
    )


def render_sidebar(user):
    """Render the authenticated user's sidebar profile."""

    with st.sidebar:
        brand(compact=True)

        username = user_value(user, "username", "Player")
        level = user_value(user, "level", 1)
        xp = user_value(user, "xp", 0)
        streak = user_value(user, "streak", 0)

        st.markdown(
            html(
                f"""
                <div class="fq-profile-card">
                    <div class="fq-avatar">{str(username)[:1].upper()}</div>
                    <div>
                        <div class="fq-profile-name">{username}</div>
                        <div class="fq-muted">Level {level} · {xp} XP</div>
                    </div>
                </div>
                <div class="fq-streak-card">
                    <span>🔥</span>
                    <div>
                        <div class="fq-streak-value">{streak} day streak</div>
                        <div class="fq-muted">Keep your quest alive</div>
                    </div>
                </div>
                """
            ),
            unsafe_allow_html=True,
        )

        st.markdown('<div class="fq-space-sm"></div>', unsafe_allow_html=True)

        if st.button(
            "🚪 Sign out",
            use_container_width=True,
            key="logout_button",
        ):
            logout_user()
            st.rerun()


def render_dashboard_home(user):
    """Render the authenticated FitQuest command center."""

    username = user_value(user, "username", "Player")
    level = user_value(user, "level", 1)
    xp = user_value(user, "xp", 0)
    streak = user_value(user, "streak", 0)
    workouts = user_value(user, "total_workouts", 0)

    render_sidebar(user)

    st.markdown(
        html(
            f"""
            <div class="fq-eyebrow">FITQUEST COMMAND CENTER</div>
            <h1 class="fq-page-title">Welcome back, {username}. <span class="fq-gradient">⚡</span></h1>
            <div class="fq-lead">
                Your AI training system is ready. Train, validate your movement,
                earn XP and build consistency.
            </div>
            """
        ),
        unsafe_allow_html=True,
    )

    st.markdown('<div class="fq-space-md"></div>', unsafe_allow_html=True)

    stat_columns = st.columns(4)
    stat_cards = [
        kpi("Level", level),
        kpi("Total XP", xp, True),
        kpi("Streak", f"{streak} 🔥"),
        kpi("Workouts", workouts),
    ]

    for column, card in zip(stat_columns, stat_cards):
        with column:
            st.markdown(card, unsafe_allow_html=True)

    st.markdown('<div class="fq-space-lg"></div>', unsafe_allow_html=True)

    st.markdown(
        html(
            """
            <div class="fq-section-label">TODAY'S QUEST</div>
            <div class="fq-quest-card">
                <div>
                    <div class="fq-quest-icon">🎯</div>
                    <div class="fq-quest-title">Complete your daily training mission</div>
                    <div class="fq-muted">
                        Open Dashboard to view today's goal and detailed progress.
                    </div>
                </div>
                <div class="fq-quest-badge">+ XP</div>
            </div>
            """
        ),
        unsafe_allow_html=True,
    )

    st.markdown('<div class="fq-space-lg"></div>', unsafe_allow_html=True)

    st.markdown(
        '<div class="fq-section-label">QUICK ACCESS</div>',
        unsafe_allow_html=True,
    )

    col1, col2, col3 = st.columns(3)

    with col1:
        st.markdown(
            html(
                """
                <div class="fq-action-card">
                    <div class="fq-action-icon">🤖</div>
                    <div class="fq-card-title">AI Workout</div>
                    <div class="fq-muted">Train with camera-based pose detection and form validation.</div>
                </div>
                """
            ),
            unsafe_allow_html=True,
        )
        if st.button("Start AI Workout →", type="primary", use_container_width=True, key="go_ai"):
            st.switch_page("pages/4_Ai_workout.py")

    with col2:
        st.markdown(
            html(
                """
                <div class="fq-action-card">
                    <div class="fq-action-icon">🎯</div>
                    <div class="fq-card-title">Challenges</div>
                    <div class="fq-muted">Choose a challenge and turn your workout into a long-term quest.</div>
                </div>
                """
            ),
            unsafe_allow_html=True,
        )
        if st.button("Explore Challenges →", use_container_width=True, key="go_challenges"):
            st.switch_page("pages/3_Challenges.py")

    with col3:
        st.markdown(
            html(
                """
                <div class="fq-action-card">
                    <div class="fq-action-icon">🏆</div>
                    <div class="fq-card-title">Leaderboard</div>
                    <div class="fq-muted">See your XP ranking and compete with other FitQuest players.</div>
                </div>
                """
            ),
            unsafe_allow_html=True,
        )
        if st.button("View Leaderboard →", use_container_width=True, key="go_leaderboard"):
            st.switch_page("pages/6_Leaderboard.py")

    st.markdown('<div class="fq-space-md"></div>', unsafe_allow_html=True)

    if workouts == 0:
        st.info(
            "🚀 Your quest starts with your first validated AI workout. "
            "Complete a correct exercise to begin earning XP."
        )
    else:
        st.success(
            f"🔥 Great progress, {username}! You have completed {workouts} workout(s) and earned {xp} XP."
        )

    st.markdown(
        '<div class="fq-footer">FITQUEST AI · COMPUTER VISION · GAMIFICATION</div>',
        unsafe_allow_html=True,
    )


# ============================================================
# APPLICATION ROUTING
# ============================================================

if not is_logged_in():
    render_auth_page()
    st.stop()


current_user = get_current_user()

if current_user is None:
    st.error("Your FitQuest profile could not be loaded.")
    st.warning("Please sign in again.")
    logout_user()
    st.stop()


render_dashboard_home(current_user)
