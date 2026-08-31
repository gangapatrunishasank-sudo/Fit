from pathlib import Path
import math
import sys
import threading
import time

import av
import cv2
import mediapipe as mp
import streamlit as st
from streamlit_webrtc import VideoProcessorBase, WebRtcMode, webrtc_streamer

# -----------------------------------------------------------------------------
# Project imports
# -----------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from utils.auth import get_current_user_id, initialize_auth, is_logged_in
from utils.database import get_user
from utils.gamification import complete_workout
from utils.ui import apply_fitquest_theme, brand, kpi, section_heading


# -----------------------------------------------------------------------------
# Page setup
# -----------------------------------------------------------------------------
st.set_page_config(
    page_title="AI Workout Arena | FitQuest AI",
    page_icon="🤖",
    layout="wide",
)
apply_fitquest_theme()
initialize_auth()


# -----------------------------------------------------------------------------
# Constants
# -----------------------------------------------------------------------------
EXERCISES = {
    "Bicep Curl": {
        "description": "Side-on arm curl with a complete extension → contraction → extension cycle.",
        "camera": "Stand sideways so one shoulder, elbow and wrist are clearly visible.",
        "ready": 145,
        "top": 65,
        "return": 135,
        "minimum_score": 80,
    },
    "Push Up": {
        "description": "Controlled push-up using a full upper-position → depth → upper-position cycle.",
        "camera": "Use a side view. Keep shoulder, elbow, hip and knee visible.",
        "ready": 145,
        "top": 95,
        "return": 140,
        "minimum_score": 80,
    },
}


# -----------------------------------------------------------------------------
# Small helpers
# -----------------------------------------------------------------------------
def angle(a, b, c):
    """Return the angle ABC in degrees."""
    a = (float(a[0]), float(a[1]))
    b = (float(b[0]), float(b[1]))
    c = (float(c[0]), float(c[1]))

    ab = (a[0] - b[0], a[1] - b[1])
    cb = (c[0] - b[0], c[1] - b[1])

    dot = ab[0] * cb[0] + ab[1] * cb[1]
    mag_ab = math.hypot(*ab)
    mag_cb = math.hypot(*cb)

    if mag_ab == 0 or mag_cb == 0:
        return 180.0

    cosine = max(-1.0, min(1.0, dot / (mag_ab * mag_cb)))
    return math.degrees(math.acos(cosine))


def clamp(value, low=0, high=100):
    return max(low, min(high, value))


def exercise_score(exercise, elbow_angle, torso_angle=None):
    """Return a conservative form score based on the current pose."""
    if exercise == "Bicep Curl":
        # Stronger scores near a safe extended or contracted position.
        if elbow_angle <= 65:
            return 96
        if elbow_angle <= 80:
            return 90
        if elbow_angle >= 145:
            return 92
        if 80 < elbow_angle < 135:
            return 84
        return 78

    # Push-up: reward a reasonably straight torso and a useful elbow range.
    score = 86
    if torso_angle is not None:
        deviation = abs(180 - torso_angle)
        if deviation <= 12:
            score += 10
        elif deviation <= 25:
            score += 3
        else:
            score -= 12

    if elbow_angle <= 100:
        score += 2
    elif elbow_angle > 165:
        score += 2
    elif elbow_angle > 125:
        score -= 4

    return int(clamp(score))


# -----------------------------------------------------------------------------
# MediaPipe
# -----------------------------------------------------------------------------
mp_pose = mp.solutions.pose
mp_drawing = mp.solutions.drawing_utils
mp_styles = mp.solutions.drawing_styles


# -----------------------------------------------------------------------------
# Thread-safe video processor
# -----------------------------------------------------------------------------
class FitQuestPoseProcessor(VideoProcessorBase):
    """Process camera frames, draw pose landmarks and validate full reps."""

    def __init__(self, exercise_name):
        self.exercise_name = exercise_name
        self.lock = threading.Lock()

        self.pose = mp_pose.Pose(
            static_image_mode=False,
            model_complexity=1,
            smooth_landmarks=True,
            enable_segmentation=False,
            min_detection_confidence=0.55,
            min_tracking_confidence=0.55,
        )

        self.reps = 0
        self.angle = 0.0
        self.score = 0
        self.stage = "waiting"
        self.status = "Waiting for camera"
        self.feedback = "Start the camera and move into a clear side view."
        self.landmarks_detected = False
        self.last_rep_score = 0
        self.total_rep_score = 0
        self.valid_rep_scores = 0
        self.last_rep_at = 0.0
        self.started_at = time.time()
        self.frame_count = 0
        self.last_frame_at = time.time()
        self.angle_history = []

    # ----- state snapshot ----------------------------------------------------
    def snapshot(self):
        with self.lock:
            return {
                "reps": self.reps,
                "angle": round(self.angle, 1),
                "score": int(self.score),
                "stage": self.stage,
                "status": self.status,
                "feedback": self.feedback,
                "landmarks": self.landmarks_detected,
                "last_rep_score": self.last_rep_score,
                "avg_score": round(
                    self.total_rep_score / self.valid_rep_scores, 1
                ) if self.valid_rep_scores else 0,
                "frames": self.frame_count,
                "last_frame_at": self.last_frame_at,
            }

    def smooth(self, value):
        self.angle_history.append(value)
        self.angle_history = self.angle_history[-5:]
        return sum(self.angle_history) / len(self.angle_history)

    def register_rep(self, score):
        now = time.time()
        if now - self.last_rep_at < 0.75:
            return False

        with self.lock:
            self.reps += 1
            self.last_rep_at = now
            self.last_rep_score = int(score)
            self.total_rep_score += int(score)
            self.valid_rep_scores += 1
        return True

    # ----- bicep curl --------------------------------------------------------
    def update_bicep(self, a):
        minimum = EXERCISES["Bicep Curl"]["minimum_score"]

        if self.stage == "waiting":
            if a >= 145:
                self.stage = "ready"
                self.status = "Ready"
                self.feedback = "Arm extended. Curl upward under control."
            else:
                self.status = "Get Ready"
                self.feedback = "Extend your arm until the elbow is nearly straight."
            return

        if self.stage == "ready":
            if a < 130:
                self.stage = "curling"
                self.status = "Curling"
                self.feedback = "Good. Keep the elbow stable and continue upward."
            return

        if self.stage == "curling":
            if a <= 70:
                if self.score >= minimum:
                    self.stage = "top"
                    self.status = "Top Position ✓"
                    self.feedback = "Good contraction. Now extend fully."
                else:
                    self.stage = "ready"
                    self.status = "Form Rejected"
                    self.feedback = "Rep not counted. Slow down and use a cleaner range."
            return

        if self.stage == "top":
            if a > 85:
                self.stage = "returning"
                self.status = "Returning"
                self.feedback = "Almost there — fully extend to lock in the rep."
            return

        if self.stage == "returning" and a >= 140:
            if self.register_rep(self.score):
                self.stage = "ready"
                self.status = "REP +1 ✓"
                self.feedback = "Excellent full repetition. Next rep!"

    # ----- push-up -----------------------------------------------------------
    def update_pushup(self, elbow_angle):
        if self.stage == "waiting":
            if elbow_angle >= 145:
                self.stage = "ready"
                self.status = "Ready"
                self.feedback = "Upper position detected. Lower with control."
            else:
                self.status = "Get Ready"
                self.feedback = "Start with your arms extended."
            return

        if self.stage == "ready":
            if elbow_angle < 130:
                self.stage = "lowering"
                self.status = "Lowering"
                self.feedback = "Keep your body aligned and continue downward."
            return

        if self.stage == "lowering":
            if elbow_angle <= 100:
                if self.score >= EXERCISES["Push Up"]["minimum_score"]:
                    self.stage = "bottom"
                    self.status = "Depth ✓"
                    self.feedback = "Good depth. Push upward."
                else:
                    self.stage = "ready"
                    self.status = "Form Rejected"
                    self.feedback = "Rep not counted. Keep your torso aligned."
            return

        if self.stage == "bottom":
            if elbow_angle > 115:
                self.stage = "pushing"
                self.status = "Pushing"
                self.feedback = "Drive back to the upper position."
            return

        if self.stage == "pushing" and elbow_angle >= 145:
            if self.register_rep(self.score):
                self.stage = "ready"
                self.status = "REP +1 ✓"
                self.feedback = "Excellent full push-up. Next rep!"

    # ----- frame processing --------------------------------------------------
    def recv(self, frame):
        image = frame.to_ndarray(format="bgr24")
        image = cv2.flip(image, 1)
        rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        results = self.pose.process(rgb)

        with self.lock:
            self.frame_count += 1
            self.last_frame_at = time.time()
            self.landmarks_detected = False

        if not results.pose_landmarks:
            with self.lock:
                self.status = "NO BODY DETECTED"
                self.feedback = "Step back and keep your full exercise side visible."
                self.score = 0
                self.angle = 0
            self._overlay(image)
            return av.VideoFrame.from_ndarray(image, format="bgr24")

        landmarks = results.pose_landmarks.landmark
        h, w, _ = image.shape

        # Choose the more visible arm so the user can stand on either side.
        left = [
            landmarks[mp_pose.PoseLandmark.LEFT_SHOULDER.value],
            landmarks[mp_pose.PoseLandmark.LEFT_ELBOW.value],
            landmarks[mp_pose.PoseLandmark.LEFT_WRIST.value],
        ]
        right = [
            landmarks[mp_pose.PoseLandmark.RIGHT_SHOULDER.value],
            landmarks[mp_pose.PoseLandmark.RIGHT_ELBOW.value],
            landmarks[mp_pose.PoseLandmark.RIGHT_WRIST.value],
        ]
        arm = left if sum(p.visibility for p in left) >= sum(p.visibility for p in right) else right

        shoulder, elbow, wrist = arm
        visible = min(shoulder.visibility, elbow.visibility, wrist.visibility) >= 0.50

        if not visible:
            with self.lock:
                self.status = "LANDMARKS UNCLEAR"
                self.feedback = "Keep shoulder, elbow and wrist clearly visible."
                self.score = 0
                self.angle = 0
            mp_drawing.draw_landmarks(
                image,
                results.pose_landmarks,
                mp_pose.POSE_CONNECTIONS,
                landmark_drawing_spec=mp_styles.get_default_pose_landmarks_style(),
            )
            self._overlay(image)
            return av.VideoFrame.from_ndarray(image, format="bgr24")

        shoulder_pt = (shoulder.x * w, shoulder.y * h)
        elbow_pt = (elbow.x * w, elbow.y * h)
        wrist_pt = (wrist.x * w, wrist.y * h)

        raw_angle = angle(shoulder_pt, elbow_pt, wrist_pt)
        smoothed = self.smooth(raw_angle)

        torso_angle = None
        if self.exercise_name == "Push Up":
            hip = landmarks[mp_pose.PoseLandmark.LEFT_HIP.value]
            ankle = landmarks[mp_pose.PoseLandmark.LEFT_ANKLE.value]
            if min(shoulder.visibility, hip.visibility, ankle.visibility) >= 0.45:
                torso_angle = angle(
                    (shoulder.x * w, shoulder.y * h),
                    (hip.x * w, hip.y * h),
                    (ankle.x * w, ankle.y * h),
                )

        score = exercise_score(self.exercise_name, smoothed, torso_angle)

        with self.lock:
            self.landmarks_detected = True
            self.angle = smoothed
            self.score = score

        if self.exercise_name == "Bicep Curl":
            self.update_bicep(smoothed)
        else:
            self.update_pushup(smoothed)

        # Draw skeleton and useful measurements.
        mp_drawing.draw_landmarks(
            image,
            results.pose_landmarks,
            mp_pose.POSE_CONNECTIONS,
            landmark_drawing_spec=mp_styles.get_default_pose_landmarks_style(),
        )

        ex = int(elbow.x * w)
        ey = int(elbow.y * h)
        cv2.circle(image, (ex, ey), 10, (34, 211, 238), -1)
        cv2.putText(
            image,
            f"{int(smoothed)} deg",
            (ex + 14, ey - 14),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )

        self._overlay(image)
        return av.VideoFrame.from_ndarray(image, format="bgr24")

    def _overlay(self, image):
        """Draw a compact HUD directly on the camera feed."""
        snap = self.snapshot()
        overlay = image.copy()
        cv2.rectangle(overlay, (18, 18), (350, 190), (7, 10, 18), -1)
        cv2.addWeighted(overlay, 0.78, image, 0.22, 0, image)

        lines = [
            (f"FITQUEST AI  |  {self.exercise_name.upper()}", 44, 0.55, (34, 211, 238)),
            (f"REPS     {snap['reps']}", 82, 0.78, (255, 255, 255)),
            (f"ANGLE   {int(snap['angle'])}°", 116, 0.62, (255, 255, 255)),
            (f"FORM    {snap['score']}/100", 148, 0.62, (52, 211, 153)),
            (snap["status"][:26], 178, 0.55, (244, 114, 182)),
        ]

        for text, y, scale, color in lines:
            cv2.putText(
                image,
                text,
                (32, y),
                cv2.FONT_HERSHEY_SIMPLEX,
                scale,
                color,
                2,
                cv2.LINE_AA,
            )

    def close(self):
        try:
            self.pose.close()
        except Exception:
            pass


# -----------------------------------------------------------------------------
# Authentication
# -----------------------------------------------------------------------------
if not is_logged_in():
    brand()
    st.title("🤖 AI Workout Arena")
    st.warning("Please log in before starting an AI workout.")
    st.stop()

user_id = get_current_user_id()
user = get_user(user_id)

if user is None:
    st.error("Your FitQuest account could not be loaded.")
    st.stop()


# -----------------------------------------------------------------------------
# Session state
# -----------------------------------------------------------------------------
if "selected_exercise" not in st.session_state:
    st.session_state.selected_exercise = "Bicep Curl"
if "last_workout_result" not in st.session_state:
    st.session_state.last_workout_result = None
if "saved_workout_key" not in st.session_state:
    st.session_state.saved_workout_key = None


# -----------------------------------------------------------------------------
# Header
# -----------------------------------------------------------------------------
brand()

st.markdown(
    '<div class="fq-eyebrow">REAL-TIME COMPUTER VISION</div>',
    unsafe_allow_html=True,
)
st.title("AI Workout Arena")
st.markdown(
    f"Train with **{user.get('username', 'FitQuest Player')}** and let FitQuest validate each complete movement before awarding the rep."
)

st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)

# User KPIs
cols = st.columns(4)
for col, html_card in zip(
    cols,
    [
        kpi("Current XP", user.get("xp", 0), True),
        kpi("Level", user.get("level", 1)),
        kpi("Streak", f"{user.get('streak', 0)} days"),
        kpi("Workouts", user.get("total_workouts", 0)),
    ],
):
    with col:
        st.markdown(html_card, unsafe_allow_html=True)

st.markdown("<div style='height:20px'></div>", unsafe_allow_html=True)


# -----------------------------------------------------------------------------
# Exercise selector
# -----------------------------------------------------------------------------
section_heading(
    "Choose your quest",
    "Start with one exercise. We can expand the AI engine to squats, lunges, shoulder presses and more after this camera pipeline is stable.",
)

exercise = st.selectbox(
    "Exercise",
    list(EXERCISES.keys()),
    index=list(EXERCISES.keys()).index(st.session_state.selected_exercise),
    label_visibility="collapsed",
)
st.session_state.selected_exercise = exercise
info = EXERCISES[exercise]

st.markdown(
    f"<div class='fq-card'><div class='fq-card-title'>🎯 {exercise}</div><div class='fq-muted'>{info['description']}</div><br><div class='fq-muted'>📷 <b>Camera setup:</b> {info['camera']}</div></div>",
    unsafe_allow_html=True,
)


# -----------------------------------------------------------------------------
# Camera
# -----------------------------------------------------------------------------
section_heading(
    "Live AI camera",
    "Click START below. Your browser will ask for camera permission the first time.",
)

st.markdown(
    """
    <div class="fq-card">
      <div class="fq-card-title">🧠 What the AI validates</div>
      <div class="fq-muted">
        Pose visibility → joint angle → movement sequence → form score → complete return → rep accepted → XP eligible.
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)

st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)

camera_key = f"fitquest-camera-{user_id}-{exercise.lower().replace(' ', '-') }"

webrtc_ctx = webrtc_streamer(
    key=camera_key,
    mode=WebRtcMode.SENDRECV,
    media_stream_constraints={
        "video": {
            "facingMode": "user",
            "width": {"ideal": 1280},
            "height": {"ideal": 720},
            "frameRate": {"ideal": 30, "max": 30},
        },
        "audio": False,
    },
    rtc_configuration={
        "iceServers": [
            {"urls": ["stun:stun.l.google.com:19302"]},
        ]
    },
    video_processor_factory=lambda: FitQuestPoseProcessor(exercise),
    async_processing=True,
)


# -----------------------------------------------------------------------------
# Connection diagnostics
# -----------------------------------------------------------------------------
if not webrtc_ctx.state.playing:
    st.info(
        "📷 Camera is stopped. Click START in the camera panel. If the browser asks for permission, choose Allow."
    )
else:
    st.success(
        "🟢 Camera session started. Stand sideways and keep the required joints visible."
    )


# -----------------------------------------------------------------------------
# Live metrics - refresh without rerunning the whole page
# -----------------------------------------------------------------------------
run_every = "1s" if webrtc_ctx.state.playing else None


@st.fragment(run_every=run_every)
def live_panel():
    processor = webrtc_ctx.video_processor

    if processor is None:
        st.markdown(
            "<div class='fq-card'><div class='fq-card-title'>Waiting for video processor…</div><div class='fq-muted'>Start the camera and allow browser access.</div></div>",
            unsafe_allow_html=True,
        )
        return

    snap = processor.snapshot()

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Reps", snap["reps"])
    m2.metric("Joint angle", f"{int(snap['angle'])}°")
    m3.metric("Form score", f"{snap['score']}/100")
    m4.metric("Stage", snap["stage"].replace("_", " ").title())

    st.progress(int(clamp(snap["score"])), text=f"AI form confidence: {snap['score']}/100")

    if snap["landmarks"]:
        st.success(f"**{snap['status']}** — {snap['feedback']}")
    else:
        st.warning(f"**{snap['status']}** — {snap['feedback']}")

    if snap["reps"] > 0:
        st.caption(
            f"Validated reps: {snap['reps']}  •  Last accepted rep: {snap['last_rep_score']}/100  •  Average accepted form: {snap['avg_score']}/100"
        )


live_panel()


# -----------------------------------------------------------------------------
# Save workout
# -----------------------------------------------------------------------------
section_heading(
    "Complete workout",
    "Only validated full repetitions can be saved. A partial or rejected movement does not earn workout XP.",
)

processor = webrtc_ctx.video_processor
snap = {"reps": 0, "avg_score": 0, "score": 0}

if processor is None:
    st.button("🏆 Complete and Save Workout", disabled=True, use_container_width=True)
else:
    snap = processor.snapshot()

    if st.button(
        "🏆 Complete and Save Workout",
        type="primary",
        use_container_width=True,
        disabled=snap["reps"] <= 0,
    ):
        reps = snap["reps"]
        form_score = snap["avg_score"] or snap["score"]
        workout_key = f"{user_id}:{exercise}:{reps}:{processor.started_at}"

        if st.session_state.saved_workout_key == workout_key:
            st.warning("This workout session has already been saved.")
        else:
            try:
                result = complete_workout(
                    user_id=user_id,
                    exercise_name=exercise,
                    reps=int(reps),
                    form_score=float(form_score),
                )
                st.session_state.last_workout_result = result
                st.session_state.saved_workout_key = workout_key
                st.success("Workout saved. XP and streak updated! 🎉")
                st.rerun()
            except Exception as exc:
                st.error(f"Could not save workout: {exc}")

if snap.get("reps", 0) <= 0:
    st.caption("Complete at least one full validated repetition before saving.")


# -----------------------------------------------------------------------------
# Last result
# -----------------------------------------------------------------------------
if st.session_state.last_workout_result:
    result = st.session_state.last_workout_result
    section_heading("Quest complete", "Your validated workout has been recorded.")

    r1, r2, r3 = st.columns(3)
    r1.metric("Validated reps", result.get("reps", 0))
    r2.metric("XP earned", result.get("xp_earned", 0))
    r3.metric("New level", result.get("level", 1))

    st.success(
        f"🔥 Streak: {result.get('streak', 0)} days  •  ⭐ Total XP: {result.get('total_xp', 0)}"
    )


# -----------------------------------------------------------------------------
# Navigation
# -----------------------------------------------------------------------------
section_heading("Continue your quest")
a, b, c = st.columns(3)
with a:
    if st.button("📊 Dashboard", use_container_width=True):
        st.switch_page("pages/2_Dashboard.py")
with b:
    if st.button("🎯 Challenges", use_container_width=True):
        st.switch_page("pages/3_Challenges.py")
with c:
    if st.button("🏆 Leaderboard", use_container_width=True):
        st.switch_page("pages/6_Leaderboard.py")

st.markdown(
    '<div class="fq-footer">FITQUEST AI • REAL-TIME POSE DETECTION • VALIDATED REP ENGINE</div>',
    unsafe_allow_html=True,
)
