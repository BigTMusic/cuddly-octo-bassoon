from fastapi import FastAPI, APIRouter, HTTPException, Request, Response, Depends, UploadFile, File
from fastapi.responses import StreamingResponse
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional, Dict, Any
import uuid
from datetime import datetime, timezone, timedelta
import httpx
from bs4 import BeautifulSoup
import asyncio
import re
import tempfile
import shutil
import resend

# Audio analysis imports
import mutagen
from mutagen.easyid3 import EasyID3
from mutagen.mp3 import MP3
from mutagen.flac import FLAC
from mutagen.mp4 import MP4
from mutagen.wave import WAVE
import librosa
import numpy as np

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# Configure Resend
resend.api_key = os.environ.get('RESEND_API_KEY', '')
NOTIFICATION_EMAIL = "lairtyler22@gmail.com"
SENDER_EMAIL = os.environ.get('SENDER_EMAIL', 'onboarding@resend.dev')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Create the main app
app = FastAPI()

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# ========== MODELS ==========

class User(BaseModel):
    model_config = ConfigDict(extra="ignore")
    user_id: str
    email: str
    name: str
    picture: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class UserSession(BaseModel):
    model_config = ConfigDict(extra="ignore")
    user_id: str
    session_token: str
    expires_at: datetime
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class SEOPreset(BaseModel):
    model_config = ConfigDict(extra="ignore")
    preset_id: str = Field(default_factory=lambda: f"preset_{uuid.uuid4().hex[:12]}")
    user_id: str
    name: str
    track_title: str
    genre: str
    generated_title: str
    generated_description: str
    generated_tags: List[str]
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class SEOPresetCreate(BaseModel):
    name: str
    track_title: str
    genre: str
    generated_title: str
    generated_description: str
    generated_tags: List[str]

class AnalyticsEvent(BaseModel):
    model_config = ConfigDict(extra="ignore")
    event_id: str = Field(default_factory=lambda: f"evt_{uuid.uuid4().hex[:12]}")
    user_id: Optional[str] = None
    event_type: str  # seo_generation, preset_saved, preset_loaded, tag_scraped
    metadata: Dict[str, Any] = {}
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class SEOGenerateRequest(BaseModel):
    track_title: str
    genre: str  # dark_trap, phonk, shadow_rap
    bpm: Optional[int] = None
    key: Optional[str] = None
    artist: Optional[str] = None

class TrendingTagsRequest(BaseModel):
    genre: str
    sources: List[str] = ["soundcloud", "youtube"]

class TrackAnalysisResponse(BaseModel):
    title: Optional[str] = None
    artist: Optional[str] = None
    album: Optional[str] = None
    bpm: Optional[int] = None
    key: Optional[str] = None
    duration_seconds: Optional[float] = None
    detected_genre: Optional[str] = None
    energy_level: Optional[str] = None  # low, medium, high
    filename: str


# ========== AUTH HELPERS ==========

async def get_current_user(request: Request) -> Optional[User]:
    """Extract and validate user from session token"""
    session_token = request.cookies.get("session_token")
    if not session_token:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            session_token = auth_header.split(" ")[1]
    
    if not session_token:
        return None
    
    session_doc = await db.user_sessions.find_one(
        {"session_token": session_token},
        {"_id": 0}
    )
    
    if not session_doc:
        return None
    
    # Check expiry with timezone awareness
    expires_at = session_doc["expires_at"]
    if isinstance(expires_at, str):
        expires_at = datetime.fromisoformat(expires_at)
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < datetime.now(timezone.utc):
        return None
    
    user_doc = await db.users.find_one(
        {"user_id": session_doc["user_id"]},
        {"_id": 0}
    )
    
    if not user_doc:
        return None
    
    return User(**user_doc)


async def require_auth(request: Request) -> User:
    """Require authentication - raises 401 if not authenticated"""
    user = await get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user


# ========== AUTH ENDPOINTS ==========

@api_router.post("/auth/session")
async def create_session(request: Request, response: Response):
    """Exchange session_id for session_token after Google OAuth"""
    body = await request.json()
    session_id = body.get("session_id")
    
    if not session_id:
        raise HTTPException(status_code=400, detail="session_id required")
    
    # Call Emergent Auth to get user data
    async with httpx.AsyncClient() as client:
        auth_response = await client.get(
            "https://demobackend.emergentagent.com/auth/v1/env/oauth/session-data",
            headers={"X-Session-ID": session_id}
        )
        
        if auth_response.status_code != 200:
            raise HTTPException(status_code=401, detail="Invalid session_id")
        
        user_data = auth_response.json()
    
    # Check if user exists
    existing_user = await db.users.find_one(
        {"email": user_data["email"]},
        {"_id": 0}
    )
    
    if existing_user:
        user_id = existing_user["user_id"]
        # Update user info if changed
        await db.users.update_one(
            {"user_id": user_id},
            {"$set": {
                "name": user_data["name"],
                "picture": user_data.get("picture")
            }}
        )
    else:
        # Create new user
        user_id = f"user_{uuid.uuid4().hex[:12]}"
        user = User(
            user_id=user_id,
            email=user_data["email"],
            name=user_data["name"],
            picture=user_data.get("picture")
        )
        user_dict = user.model_dump()
        user_dict["created_at"] = user_dict["created_at"].isoformat()
        await db.users.insert_one(user_dict)
    
    # Create session
    session_token = user_data.get("session_token", f"sess_{uuid.uuid4().hex}")
    expires_at = datetime.now(timezone.utc) + timedelta(days=7)
    
    session = UserSession(
        user_id=user_id,
        session_token=session_token,
        expires_at=expires_at
    )
    session_dict = session.model_dump()
    session_dict["created_at"] = session_dict["created_at"].isoformat()
    session_dict["expires_at"] = session_dict["expires_at"].isoformat()
    
    # Remove old sessions for this user
    await db.user_sessions.delete_many({"user_id": user_id})
    await db.user_sessions.insert_one(session_dict)
    
    # Set cookie
    response.set_cookie(
        key="session_token",
        value=session_token,
        httponly=True,
        secure=True,
        samesite="none",
        max_age=7 * 24 * 60 * 60,
        path="/"
    )
    
    # Get user for response
    user_doc = await db.users.find_one({"user_id": user_id}, {"_id": 0})
    
    return {"user": user_doc, "session_token": session_token}


@api_router.get("/auth/me")
async def get_me(request: Request):
    """Get current authenticated user"""
    user = await get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user.model_dump()


@api_router.post("/auth/logout")
async def logout(request: Request, response: Response):
    """Logout user"""
    session_token = request.cookies.get("session_token")
    if session_token:
        await db.user_sessions.delete_many({"session_token": session_token})
    
    response.delete_cookie(key="session_token", path="/")
    return {"message": "Logged out"}


# ========== SEO GENERATION ==========

# Musical key names mapping
KEY_NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']

def detect_key(y, sr):
    """Detect musical key from audio using chroma features"""
    try:
        # Compute chroma features
        chroma = librosa.feature.chroma_cqt(y=y, sr=sr)
        # Sum chroma across time
        chroma_sum = np.sum(chroma, axis=1)
        # Find dominant pitch class
        key_idx = int(np.argmax(chroma_sum))
        
        # Determine major/minor using chroma patterns
        # Simplified: check if minor third is stronger than major third
        minor_third_idx = (key_idx + 3) % 12
        major_third_idx = (key_idx + 4) % 12
        
        if chroma_sum[minor_third_idx] > chroma_sum[major_third_idx]:
            return f"{KEY_NAMES[key_idx]} Minor"
        else:
            return f"{KEY_NAMES[key_idx]} Major"
    except Exception as e:
        logger.error(f"Key detection error: {e}")
        return None

def detect_energy_level(y, sr):
    """Detect energy level from audio"""
    try:
        # Compute RMS energy
        rms = librosa.feature.rms(y=y)[0]
        avg_rms = float(np.mean(rms))
        
        if avg_rms < 0.05:
            return "low"
        elif avg_rms < 0.15:
            return "medium"
        else:
            return "high"
    except Exception:
        return "medium"

def extract_metadata(file_path: str, filename: str) -> Dict[str, Any]:
    """Extract metadata from audio file using mutagen"""
    metadata = {"filename": filename}
    
    try:
        # Try to load with mutagen
        audio = mutagen.File(file_path, easy=True)
        
        if audio is not None:
            # Extract common tags
            if 'title' in audio:
                metadata['title'] = str(audio['title'][0]) if audio['title'] else None
            if 'artist' in audio:
                metadata['artist'] = str(audio['artist'][0]) if audio['artist'] else None
            if 'album' in audio:
                metadata['album'] = str(audio['album'][0]) if audio['album'] else None
            
            # Get duration
            if hasattr(audio, 'info') and hasattr(audio.info, 'length'):
                metadata['duration_seconds'] = float(audio.info.length)
    except Exception as e:
        logger.error(f"Metadata extraction error: {e}")
    
    # Fallback: extract title from filename
    if not metadata.get('title'):
        # Remove extension and clean up filename
        name = Path(filename).stem
        # Replace common separators with spaces
        name = re.sub(r'[-_]', ' ', name)
        # Clean up multiple spaces
        name = re.sub(r'\s+', ' ', name).strip()
        metadata['title'] = name
    
    return metadata

def analyze_audio(file_path: str) -> Dict[str, Any]:
    """Analyze audio for BPM and key detection using librosa"""
    analysis = {}
    
    try:
        # Load audio file (limit to 60 seconds for speed)
        y, sr = librosa.load(file_path, duration=60, sr=22050)
        
        # Detect BPM
        tempo, _ = librosa.beat.beat_track(y=y, sr=sr)
        # Handle both scalar and array returns from different librosa versions
        if hasattr(tempo, '__len__'):
            analysis['bpm'] = int(round(float(tempo[0])))
        else:
            analysis['bpm'] = int(round(float(tempo)))
        
        # Detect key
        key = detect_key(y, sr)
        if key:
            analysis['key'] = key
        
        # Detect energy level
        analysis['energy_level'] = detect_energy_level(y, sr)
        
        # Get duration if not already set
        analysis['duration_seconds'] = float(librosa.get_duration(y=y, sr=sr))
        
    except Exception as e:
        logger.error(f"Audio analysis error: {e}")
    
    return analysis

def suggest_genre(bpm: Optional[int], key: Optional[str], energy: Optional[str]) -> str:
    """Suggest genre based on audio characteristics - uses comprehensive genre mapping"""
    return suggest_genre_from_analysis(bpm, key, energy)


@api_router.post("/track/analyze", response_model=TrackAnalysisResponse)
async def analyze_track(file: UploadFile = File(...)):
    """Upload and analyze an audio track for metadata and audio characteristics"""
    
    # Validate file type
    allowed_extensions = {'.mp3', '.wav', '.flac', '.m4a', '.aac', '.ogg'}
    file_ext = Path(file.filename).suffix.lower()
    
    if file_ext not in allowed_extensions:
        raise HTTPException(
            status_code=400, 
            detail=f"Unsupported file format. Allowed: {', '.join(allowed_extensions)}"
        )
    
    # Create temp file
    temp_dir = tempfile.mkdtemp()
    temp_path = os.path.join(temp_dir, file.filename)
    
    try:
        # Save uploaded file
        with open(temp_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        
        # Extract metadata
        metadata = extract_metadata(temp_path, file.filename)
        
        # Analyze audio
        analysis = analyze_audio(temp_path)
        
        # Merge results
        result = {
            **metadata,
            **analysis
        }
        
        # Suggest genre based on analysis
        result['detected_genre'] = suggest_genre(
            result.get('bpm'),
            result.get('key'),
            result.get('energy_level')
        )
        
        return TrackAnalysisResponse(**result)
        
    except Exception as e:
        logger.error(f"Track analysis failed: {e}")
        raise HTTPException(status_code=500, detail=f"Analysis failed: {str(e)}")
    finally:
        # Cleanup temp files
        try:
            shutil.rmtree(temp_dir)
        except Exception:
            pass


GENRE_PROMPTS = {
    # === TRAP & HIP-HOP SUBGENRES ===
    "dark_trap": """[GENRE_CONTEXT: DARK_TRAP]
You are an SEO expert for Dark Trap music. Focus on:
- [BASS_BOOST] heavy 808s and sub-bass
- [DARK_MELODY] minor keys, haunting synths
- [TRAP_DRUMS] aggressive hi-hats, snares
- [ATMOSPHERE] dark, menacing, underground vibes""",
    
    "phonk": """[GENRE_CONTEXT: PHONK]
You are an SEO expert for Phonk music. Focus on:
- [COWBELL] signature cowbell rhythms
- [DRIFT_AESTHETIC] racing, drifting car culture
- [MEMPHIS_SAMPLE] vintage Memphis rap samples
- [BASS_HEAVY] distorted 808 bass patterns""",
    
    "shadow_rap": """[GENRE_CONTEXT: SHADOW_RAP]
You are an SEO expert for Shadow Rap music. Focus on:
- [DARK_LYRICAL] introspective, dark themes
- [MINIMAL_BEAT] stripped-down production
- [ATMOSPHERE] ethereal, ghostly soundscapes
- [UNDERGROUND] raw, unpolished authenticity""",

    "hard_trap": """[GENRE_CONTEXT: HARD_TRAP]
You are an SEO expert for Hard Trap music. Focus on:
- [AGGRESSIVE_808] punchy, distorted bass
- [HARD_DRUMS] heavy-hitting kicks and snares
- [ENERGY] high-intensity, mosh pit vibes
- [FESTIVAL] main stage energy""",

    "melodic_trap": """[GENRE_CONTEXT: MELODIC_TRAP]
You are an SEO expert for Melodic Trap music. Focus on:
- [EMOTIONAL] sad, introspective melodies
- [GUITAR_LOOPS] acoustic and electric guitar samples
- [VOCAL_CHOPS] pitched vocal samples
- [VIBES] late night, emotional atmosphere""",

    "drill": """[GENRE_CONTEXT: DRILL]
You are an SEO expert for Drill music. Focus on:
- [SLIDE_808] signature sliding bass patterns
- [UK_DRILL] UK drill influence and patterns
- [DARK_ENERGY] aggressive, street energy
- [HI_HAT_ROLLS] rapid hi-hat patterns""",

    "uk_drill": """[GENRE_CONTEXT: UK_DRILL]
You are an SEO expert for UK Drill music. Focus on:
- [LONDON_SOUND] authentic UK street sound
- [SLIDING_BASS] signature 808 slides
- [DARK_PIANO] minor key piano melodies
- [GRIME_INFLUENCE] grime and garage roots""",

    "ny_drill": """[GENRE_CONTEXT: NY_DRILL]
You are an SEO expert for NY Drill music. Focus on:
- [BRONX_SOUND] New York street energy
- [SAMPLE_DRILL] sample-based drill beats
- [AGGRESSIVE] raw, aggressive delivery
- [BROOKLYN] borough pride and authenticity""",

    "plugg": """[GENRE_CONTEXT: PLUGG]
You are an SEO expert for Plugg/Pluggnb music. Focus on:
- [DREAMLIKE] ethereal, dreamy synths
- [SOFT_808] pillowy, rounded bass
- [PLUGG_BELLS] signature bell melodies
- [AESTHETIC] chill, spacey vibes""",

    "rage": """[GENRE_CONTEXT: RAGE]
You are an SEO expert for Rage Beat music. Focus on:
- [SYNTH_HEAVY] aggressive synth leads
- [PLAYBOI_CARTI] WLR-inspired sounds
- [DISTORTED] heavy distortion and saturation
- [HYPERPOP] hyperpop influence""",

    "memphis_rap": """[GENRE_CONTEXT: MEMPHIS_RAP]
You are an SEO expert for Memphis Rap music. Focus on:
- [THREE_6_MAFIA] classic Memphis influence
- [HORRORCORE] dark, horror themes
- [LO_FI] gritty, lo-fi production
- [CRUNK] crunk energy and bounce""",

    "boom_bap": """[GENRE_CONTEXT: BOOM_BAP]
You are an SEO expert for Boom Bap music. Focus on:
- [CLASSIC_HIP_HOP] golden era vibes
- [SAMPLE_CHOP] soul and jazz samples
- [DUSTY_DRUMS] vinyl crackle aesthetic
- [LYRICAL] bars and wordplay focus""",

    "lo_fi_hip_hop": """[GENRE_CONTEXT: LO_FI_HIP_HOP]
You are an SEO expert for Lo-Fi Hip Hop music. Focus on:
- [CHILL_BEATS] study and relaxation vibes
- [VINYL_CRACKLE] warm, nostalgic texture
- [JAZZ_SAMPLES] smooth jazz influence
- [ANIME_AESTHETIC] lo-fi girl vibes""",

    "cloud_rap": """[GENRE_CONTEXT: CLOUD_RAP]
You are an SEO expert for Cloud Rap music. Focus on:
- [ETHEREAL] spacey, atmospheric production
- [REVERB_HEAVY] drenched in reverb
- [YUNG_LEAN] sad boys influence
- [DREAMY] hazy, druggy atmosphere""",

    # === PHONK SUBGENRES ===
    "drift_phonk": """[GENRE_CONTEXT: DRIFT_PHONK]
You are an SEO expert for Drift Phonk music. Focus on:
- [COWBELL_HEAVY] aggressive cowbell patterns
- [CAR_CULTURE] drifting, racing aesthetic
- [BASS_BOOST] extreme sub bass
- [TIKTOK_VIRAL] viral drift edit sound""",

    "brazilian_phonk": """[GENRE_CONTEXT: BRAZILIAN_PHONK]
You are an SEO expert for Brazilian Phonk music. Focus on:
- [FUNK_INFLUENCE] Brazilian funk roots
- [AGGRESSIVE] high-energy aggression
- [BAILE_FUNK] favela party vibes
- [GYMTOK] workout motivation sound""",

    "house_phonk": """[GENRE_CONTEXT: HOUSE_PHONK]
You are an SEO expert for House Phonk music. Focus on:
- [FOUR_ON_FLOOR] house kick patterns
- [PHONK_SAMPLES] Memphis vocal chops
- [CLUB_READY] dance floor energy
- [HYBRID] phonk meets house fusion""",

    "opium_phonk": """[GENRE_CONTEXT: OPIUM_PHONK]
You are an SEO expert for Opium Phonk music. Focus on:
- [DARK_AMBIENT] ambient, dark atmosphere
- [SLOW_TEMPO] slower, hypnotic tempo
- [PSYCHEDELIC] trippy, mind-bending
- [UNDERGROUND] cult following aesthetic""",

    # === ELECTRONIC & EDM ===
    "wave": """[GENRE_CONTEXT: WAVE]
You are an SEO expert for Wave music. Focus on:
- [EMOTIONAL] melancholic, emotional synths
- [ATMOSPHERIC] ambient soundscapes
- [KAREFUL] wave scene pioneers
- [PURPLE_AESTHETIC] purple and blue visuals""",

    "hardwave": """[GENRE_CONTEXT: HARDWAVE]
You are an SEO expert for Hardwave music. Focus on:
- [AGGRESSIVE_WAVE] harder wave sounds
- [DISTORTED] heavy distortion
- [DARK_SYNTHS] dark synth leads
- [UNDERGROUND] niche community""",

    "dubstep": """[GENRE_CONTEXT: DUBSTEP]
You are an SEO expert for Dubstep music. Focus on:
- [BASS_DROP] heavy bass drops
- [WOBBLE] signature wobble bass
- [SKRILLEX] brostep influence
- [FESTIVAL] mainstage energy""",

    "riddim": """[GENRE_CONTEXT: RIDDIM]
You are an SEO expert for Riddim Dubstep music. Focus on:
- [MINIMAL_DUBSTEP] stripped-down dubstep
- [TRIPLET_PATTERNS] triplet rhythms
- [HEADBANG] mosh pit ready
- [UNDERGROUND_BASS] bass music scene""",

    "future_bass": """[GENRE_CONTEXT: FUTURE_BASS]
You are an SEO expert for Future Bass music. Focus on:
- [SUPERSAWS] lush supersaw chords
- [VOCAL_CHOPS] chopped vocal samples
- [FLUME] flume-style production
- [COLORFUL] bright, uplifting energy""",

    "house": """[GENRE_CONTEXT: HOUSE]
You are an SEO expert for House music. Focus on:
- [FOUR_ON_FLOOR] classic house kick
- [GROOVE] infectious groove
- [CHICAGO] house music roots
- [CLUB_CULTURE] dance floor vibes""",

    "tech_house": """[GENRE_CONTEXT: TECH_HOUSE]
You are an SEO expert for Tech House music. Focus on:
- [MINIMAL] stripped-back production
- [ROLLING_BASS] rolling basslines
- [IBIZA] club and festival sound
- [FISHER] tech house mainstream""",

    "deep_house": """[GENRE_CONTEXT: DEEP_HOUSE]
You are an SEO expert for Deep House music. Focus on:
- [SOULFUL] soulful, emotional chords
- [DEEP_BASS] warm, deep basslines
- [SUNSET] beach and sunset vibes
- [MELODIC] melodic progression""",

    "techno": """[GENRE_CONTEXT: TECHNO]
You are an SEO expert for Techno music. Focus on:
- [INDUSTRIAL] industrial, mechanical sounds
- [BERLIN] Berlin warehouse vibes
- [HYPNOTIC] hypnotic, repetitive patterns
- [DARK_TECHNO] dark, driving energy""",

    "hardstyle": """[GENRE_CONTEXT: HARDSTYLE]
You are an SEO expert for Hardstyle music. Focus on:
- [HARD_KICK] signature hardstyle kick
- [EUPHORIC] euphoric melodies
- [DEFQON] festival anthem sound
- [150_BPM] high energy tempo""",

    "drum_and_bass": """[GENRE_CONTEXT: DRUM_AND_BASS]
You are an SEO expert for Drum and Bass music. Focus on:
- [BREAKBEATS] fast breakbeat patterns
- [ROLLING] rolling basslines
- [JUNGLE] jungle and rave roots
- [174_BPM] high tempo energy""",

    "jungle": """[GENRE_CONTEXT: JUNGLE]
You are an SEO expert for Jungle music. Focus on:
- [AMEN_BREAK] chopped breaks
- [RAGGA] reggae and dancehall influence
- [90S_RAVE] classic rave sound
- [BREAKCORE] breakbeat intensity""",

    "uk_garage": """[GENRE_CONTEXT: UK_GARAGE]
You are an SEO expert for UK Garage music. Focus on:
- [2_STEP] signature 2-step rhythm
- [SKIPPY] skippy drum patterns
- [VOCAL_GARAGE] garage vocal chops
- [LONDON] UK club culture""",

    "jersey_club": """[GENRE_CONTEXT: JERSEY_CLUB]
You are an SEO expert for Jersey Club music. Focus on:
- [BED_SQUEAK] signature bed squeak sample
- [FAST_TEMPO] 130-140 BPM energy
- [NEWARK] New Jersey scene
- [TWERK] dance floor bounce""",

    "baltimore_club": """[GENRE_CONTEXT: BALTIMORE_CLUB]
You are an SEO expert for Baltimore Club music. Focus on:
- [BREAKBEAT] fast breakbeats
- [CALL_RESPONSE] call and response vocals
- [BOUNCE] high energy bounce
- [DMV] DMV regional sound""",

    # === AMBIENT & EXPERIMENTAL ===
    "ambient": """[GENRE_CONTEXT: AMBIENT]
You are an SEO expert for Ambient music. Focus on:
- [ATMOSPHERIC] expansive soundscapes
- [MEDITATION] relaxation and focus
- [TEXTURE] rich sonic textures
- [BRIAN_ENO] ambient music pioneer""",

    "dark_ambient": """[GENRE_CONTEXT: DARK_AMBIENT]
You are an SEO expert for Dark Ambient music. Focus on:
- [HORROR] horror soundtrack vibes
- [DRONE] droning, ominous tones
- [CINEMATIC] film score quality
- [UNSETTLING] eerie atmosphere""",

    "experimental": """[GENRE_CONTEXT: EXPERIMENTAL]
You are an SEO expert for Experimental music. Focus on:
- [AVANT_GARDE] boundary-pushing sounds
- [GLITCH] glitch and noise elements
- [UNCONVENTIONAL] unique sound design
- [ART_MUSIC] artistic expression""",

    "industrial": """[GENRE_CONTEXT: INDUSTRIAL]
You are an SEO expert for Industrial music. Focus on:
- [MECHANICAL] harsh, mechanical sounds
- [NINE_INCH_NAILS] industrial rock influence
- [DISTORTED] heavy distortion
- [AGGRESSIVE] aggressive, confrontational""",

    "synthwave": """[GENRE_CONTEXT: SYNTHWAVE]
You are an SEO expert for Synthwave music. Focus on:
- [RETRO] 80s nostalgia aesthetic
- [NEON] neon-lit visuals
- [OUTRUN] outrun game aesthetic
- [ANALOG_SYNTH] vintage synth sounds""",

    "darksynth": """[GENRE_CONTEXT: DARKSYNTH]
You are an SEO expert for Darksynth music. Focus on:
- [HORROR_SYNTH] horror movie influence
- [AGGRESSIVE_RETRO] aggressive 80s sound
- [PERTURBATOR] darksynth pioneers
- [CYBERPUNK] dystopian themes""",

    "vaporwave": """[GENRE_CONTEXT: VAPORWAVE]
You are an SEO expert for Vaporwave music. Focus on:
- [AESTHETIC] A E S T H E T I C vibes
- [SLOWED_REVERB] slowed and reverbed samples
- [MALL_SOFT] mallsoft influence
- [INTERNET_ART] internet art movement""",

    # === R&B & SOUL ===
    "rnb": """[GENRE_CONTEXT: RNB]
You are an SEO expert for R&B music. Focus on:
- [SMOOTH] silky smooth production
- [VOCAL_FOCUSED] singer spotlight
- [ROMANTIC] love and relationships
- [GROOVE] infectious rhythm""",

    "alternative_rnb": """[GENRE_CONTEXT: ALTERNATIVE_RNB]
You are an SEO expert for Alternative R&B music. Focus on:
- [EXPERIMENTAL] genre-bending production
- [THE_WEEKND] dark R&B influence
- [FRANK_OCEAN] artistic expression
- [MOODY] atmospheric, moody vibes""",

    "neo_soul": """[GENRE_CONTEXT: NEO_SOUL]
You are an SEO expert for Neo Soul music. Focus on:
- [ORGANIC] live instrument feel
- [ERYKAH_BADU] neo soul legends
- [CONSCIOUS] conscious, spiritual themes
- [JAZZY] jazz-influenced chords""",

    "trapsoul": """[GENRE_CONTEXT: TRAPSOUL]
You are an SEO expert for Trapsoul music. Focus on:
- [BRYSON_TILLER] trapsoul originator
- [TRAP_MEETS_RNB] trap drums with R&B melodies
- [LATE_NIGHT] late night vibes
- [EMOTIONAL] emotional vulnerability""",

    # === REGGAE & CARIBBEAN ===
    "reggae": """[GENRE_CONTEXT: REGGAE]
You are an SEO expert for Reggae music. Focus on:
- [ONE_DROP] signature one drop rhythm
- [JAMAICA] Jamaican roots
- [POSITIVE_VIBES] positive messages
- [BOB_MARLEY] reggae legends""",

    "dancehall": """[GENRE_CONTEXT: DANCEHALL]
You are an SEO expert for Dancehall music. Focus on:
- [BASHMENT] party energy
- [CARIBBEAN] Caribbean flavor
- [RIDDIM_TRACK] riddim-based production
- [WINE_UP] dance floor ready""",

    "afrobeats": """[GENRE_CONTEXT: AFROBEATS]
You are an SEO expert for Afrobeats music. Focus on:
- [AFRICAN] West African rhythms
- [BURNA_BOY] Afrobeats stars
- [PERCUSSION] complex percussion patterns
- [GLOBAL] worldwide appeal""",

    "amapiano": """[GENRE_CONTEXT: AMAPIANO]
You are an SEO expert for Amapiano music. Focus on:
- [SOUTH_AFRICAN] South African house
- [LOG_DRUM] signature log drum bass
- [SHAKER] shaker percussion
- [PIANO_STABS] piano chord stabs""",

    # === LATIN & REGIONAL ===
    "reggaeton": """[GENRE_CONTEXT: REGGAETON]
You are an SEO expert for Reggaeton music. Focus on:
- [DEMBOW] signature dembow rhythm
- [LATIN] Latin urban sound
- [PERREO] dance floor energy
- [BAD_BUNNY] reggaeton stars""",

    "latin_trap": """[GENRE_CONTEXT: LATIN_TRAP]
You are an SEO expert for Latin Trap music. Focus on:
- [SPANISH_BARS] Spanish language rap
- [TRAP_LATINO] Latin trap scene
- [ANUEL_AA] Latin trap pioneers
- [URBAN_LATINO] urban Latin culture""",

    "corridos_tumbados": """[GENRE_CONTEXT: CORRIDOS_TUMBADOS]
You are an SEO expert for Corridos Tumbados music. Focus on:
- [MEXICAN] modern Mexican regional
- [TRAP_CORRIDO] trap meets corrido
- [NATANAEL_CANO] corridos tumbados pioneer
- [SIERREÑO] regional Mexican roots""",

    "funk_brasileiro": """[GENRE_CONTEXT: FUNK_BRASILEIRO]
You are an SEO expert for Brazilian Funk music. Focus on:
- [BAILE_FUNK] favela party sound
- [BRAZILIAN] Rio de Janeiro scene
- [ANITTA] funk carioca stars
- [TAMBORZÃO] signature drum pattern""",

    # === POP & CROSSOVER ===
    "hyperpop": """[GENRE_CONTEXT: HYPERPOP]
You are an SEO expert for Hyperpop music. Focus on:
- [GLITCHY] glitchy, maximalist production
- [100_GECS] hyperpop pioneers
- [DISTORTED_VOCALS] pitch-shifted vocals
- [CHAOTIC] chaotic, overwhelming energy""",

    "pop": """[GENRE_CONTEXT: POP]
You are an SEO expert for Pop music. Focus on:
- [MAINSTREAM] radio-ready sound
- [CATCHY] catchy hooks and melodies
- [COMMERCIAL] commercial appeal
- [STREAMING] playlist-friendly""",

    "indie": """[GENRE_CONTEXT: INDIE]
You are an SEO expert for Indie music. Focus on:
- [INDEPENDENT] independent artist vibes
- [AUTHENTIC] authentic expression
- [BEDROOM_PRODUCER] DIY aesthetic
- [ALTERNATIVE] alternative sound""",

    "cinematic": """[GENRE_CONTEXT: CINEMATIC]
You are an SEO expert for Cinematic music. Focus on:
- [FILM_SCORE] movie soundtrack quality
- [ORCHESTRAL] orchestral elements
- [EPIC] epic, dramatic builds
- [TRAILER_MUSIC] trailer-worthy impact""",

    "gaming": """[GENRE_CONTEXT: GAMING]
You are an SEO expert for Gaming music. Focus on:
- [VIDEO_GAME] gaming soundtrack vibes
- [STREAM_MUSIC] Twitch streamer friendly
- [ESPORTS] competitive gaming energy
- [8_BIT] chiptune influence""",

    # === DEFAULT/GENERAL ===
    "general": """[GENRE_CONTEXT: GENERAL]
You are an SEO expert for music production. Focus on:
- [VERSATILE] broad appeal production
- [QUALITY] professional sound quality
- [TRENDING] current music trends
- [PRODUCER] producer/beatmaker focus"""
}

# Genre detection mapping based on audio characteristics
GENRE_BPM_RANGES = {
    # Slow (60-90 BPM)
    (60, 90): ["lo_fi_hip_hop", "ambient", "rnb", "neo_soul", "trapsoul", "cloud_rap"],
    # Mid-slow (90-110 BPM)
    (90, 110): ["boom_bap", "reggae", "vaporwave", "alternative_rnb"],
    # Mid (110-130 BPM)
    (110, 130): ["afrobeats", "amapiano", "dancehall", "reggaeton", "latin_trap", "funk_brasileiro", "jersey_club"],
    # Mid-fast (130-145 BPM)
    (130, 145): ["phonk", "drift_phonk", "house", "tech_house", "deep_house", "uk_garage", "dark_trap", "drill", "uk_drill", "ny_drill"],
    # Fast (145-160 BPM)
    (145, 160): ["hard_trap", "rage", "dubstep", "riddim", "brazilian_phonk", "hardstyle"],
    # Very fast (160-180 BPM)
    (160, 180): ["drum_and_bass", "jungle", "techno"],
}


def suggest_genre_from_analysis(bpm: Optional[int], key: Optional[str], energy: Optional[str]) -> str:
    """Suggest genre based on comprehensive audio characteristics"""
    if bpm is None:
        return "dark_trap"  # Default
    
    # Find matching BPM range
    candidates = []
    for (min_bpm, max_bpm), genres in GENRE_BPM_RANGES.items():
        if min_bpm <= bpm <= max_bpm:
            candidates.extend(genres)
    
    if not candidates:
        return "general"
    
    # Refine based on energy level
    if energy == "high":
        high_energy_genres = ["phonk", "drift_phonk", "hard_trap", "rage", "dubstep", "riddim", 
                             "brazilian_phonk", "hardstyle", "drum_and_bass", "drill", "uk_drill"]
        matches = [g for g in candidates if g in high_energy_genres]
        if matches:
            return matches[0]
    elif energy == "low":
        low_energy_genres = ["lo_fi_hip_hop", "ambient", "cloud_rap", "rnb", "trapsoul", 
                            "neo_soul", "vaporwave", "deep_house"]
        matches = [g for g in candidates if g in low_energy_genres]
        if matches:
            return matches[0]
    
    # Return first candidate as default
    return candidates[0] if candidates else "dark_trap"


@api_router.post("/seo/generate")
async def generate_seo(request_data: SEOGenerateRequest, request: Request):
    """Generate SEO metadata using Claude AI"""
    from emergentintegrations.llm.chat import LlmChat, UserMessage
    
    # Get genre-specific context, or create dynamic one for unknown genres
    if request_data.genre in GENRE_PROMPTS:
        genre_context = GENRE_PROMPTS[request_data.genre]
    else:
        # Dynamic genre context for any genre not in our list
        genre_name = request_data.genre.replace('_', ' ').title()
        genre_context = f"""[GENRE_CONTEXT: {request_data.genre.upper()}]
You are an SEO expert for {genre_name} music. Focus on:
- [AUTHENTIC] authentic {genre_name} sound and culture
- [TRENDING] current trends in {genre_name}
- [COMMUNITY] {genre_name} community and scene
- [PRODUCTION] genre-specific production techniques"""
    
    # Build track details section with all available info
    track_details = f"[TRACK_TITLE]: {request_data.track_title}\n[GENRE]: {request_data.genre.replace('_', ' ').title()}"
    
    if request_data.bpm:
        track_details += f"\n[BPM]: {request_data.bpm}"
    if request_data.key:
        track_details += f"\n[KEY]: {request_data.key}"
    if request_data.artist:
        track_details += f"\n[ARTIST]: {request_data.artist}"
    
    system_message = f"""You are BIG T's AI SEO Optimizer for music tracks.
{genre_context}

[OUTPUT_FORMAT]
Generate SEO metadata for SoundCloud and YouTube.
Use [TECHNICAL_MARKERS] in square brackets for emphasis.
Include @BigTDarkBeats handle in descriptions.

Links to include:
- SoundCloud: https://on.soundcloud.com/ePyTU8jmTwTOA3sEDV
- YouTube: https://youtube.com/@BigTDarkBeats

[STYLE_REQUIREMENTS]
- Titles: ALL CAPS with fire emojis, include BPM if provided
- Descriptions: Professional but edgy, mention key/BPM for producers
- Tags: Mix trending and niche hashtags, include BPM-specific tags"""

    user_prompt = f"""Generate optimized SEO metadata for this track:

{track_details}

Provide:
1. [SEO_TITLE] - Optimized title for SoundCloud/YouTube (include @BigTDarkBeats, include BPM if provided)
2. [SEO_DESCRIPTION] - Full description with links, call-to-action, and technical details for producers
3. [TAG_CLOUD] - 15-20 relevant hashtags for discovery (include BPM tag if BPM provided)

Format as JSON:
{{"title": "...", "description": "...", "tags": ["#tag1", "#tag2", ...]}}"""

    try:
        api_key = os.environ.get('EMERGENT_LLM_KEY')
        if not api_key:
            raise HTTPException(status_code=500, detail="LLM API key not configured")
        
        chat = LlmChat(
            api_key=api_key,
            session_id=f"seo_{uuid.uuid4().hex[:8]}",
            system_message=system_message
        ).with_model("anthropic", "claude-sonnet-4-5-20250929")
        
        user_message = UserMessage(text=user_prompt)
        response = await chat.send_message(user_message)
        
        # Parse JSON from response
        import json
        json_match = re.search(r'\{[^{}]*\}', response, re.DOTALL)
        if json_match:
            seo_data = json.loads(json_match.group())
        else:
            # Fallback if no JSON found
            seo_data = {
                "title": f"🔥 {request_data.track_title.upper()} (Official Audio) | BIG T MUSIC @BigTDarkBeats",
                "description": response,
                "tags": ["#BigTMusic", "#DarkTrap", "#Phonk", "#TypeBeat"]
            }
        
        # Log analytics
        user = await get_current_user(request)
        await log_analytics(
            user_id=user.user_id if user else None,
            event_type="seo_generation",
            metadata={"genre": request_data.genre, "track_title": request_data.track_title}
        )
        
        return seo_data
        
    except Exception as e:
        logger.error(f"SEO generation error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ========== TRENDING TAGS SCRAPER ==========

async def scrape_soundcloud_tags(genre: str) -> List[str]:
    """Scrape trending tags from SoundCloud genre pages"""
    genre_urls = {
        "dark_trap": "https://soundcloud.com/tags/dark%20trap",
        "phonk": "https://soundcloud.com/tags/phonk",
        "shadow_rap": "https://soundcloud.com/tags/underground%20rap"
    }
    
    tags = []
    url = genre_urls.get(genre, genre_urls["dark_trap"])
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(url, timeout=10.0)
            if response.status_code == 200:
                soup = BeautifulSoup(response.text, 'html.parser')
                # Extract tags from page
                tag_elements = soup.find_all(['a', 'span'], class_=lambda x: x and 'tag' in str(x).lower())
                for elem in tag_elements[:15]:
                    tag_text = elem.get_text(strip=True)
                    if tag_text and not tag_text.startswith('#'):
                        tags.append(f"#{tag_text.replace(' ', '')}")
    except Exception as e:
        logger.error(f"SoundCloud scrape error: {e}")
    
    # Add known trending tags as fallback
    fallback_tags = {
        "dark_trap": ["#DarkTrap", "#TrapBeats", "#808Bass", "#DarkVibes", "#UndergroundTrap", "#HardTrap", "#AggressiveBeats"],
        "phonk": ["#Phonk", "#DriftPhonk", "#MemphisPhonk", "#Cowbell", "#PhonkBeats", "#DriftMusic", "#RacingMusic"],
        "shadow_rap": ["#ShadowRap", "#UndergroundRap", "#DarkHipHop", "#LoFiRap", "#RawRap", "#AlternativeRap"]
    }
    
    tags.extend(fallback_tags.get(genre, fallback_tags["dark_trap"]))
    return list(set(tags))[:20]


async def scrape_youtube_tags(genre: str) -> List[str]:
    """Get trending YouTube music tags for genre"""
    # Comprehensive YouTube tags by genre category
    youtube_tags = {
        # Trap & Hip-Hop
        "dark_trap": ["#TypeBeat", "#FreeForProfit", "#DarkBeat", "#TrapBeat2026", "#ProducerLife", "#BeatMaker", "#StudioVibes"],
        "phonk": ["#PhonkTypebeat", "#DriftEdit", "#CarEdit", "#PhonkMusic2026", "#MemphisRap", "#HousePhonk", "#BrazilianPhonk"],
        "shadow_rap": ["#UndergroundTypebeat", "#DarkRap", "#CloudRap", "#ExperimentalRap", "#LoFiBeat", "#ChillBeat"],
        "hard_trap": ["#HardTrap", "#AggressiveBeat", "#FestivalTrap", "#EDMTrap", "#BangerBeat"],
        "melodic_trap": ["#MelodicTrap", "#SadBeat", "#EmotionalBeat", "#GuitarBeat", "#VocalChops"],
        "drill": ["#DrillBeat", "#DrillTypebeat", "#UKDrill", "#NYDrill", "#ChicagoDrill"],
        "uk_drill": ["#UKDrillBeat", "#LondonDrill", "#UKRap", "#GrimeBeat"],
        "ny_drill": ["#NYDrillBeat", "#BronxDrill", "#BrooklynDrill", "#NYRap"],
        "plugg": ["#PluggBeat", "#Pluggnb", "#DreamyBeat", "#PluggTypebeat"],
        "rage": ["#RageBeat", "#PlayboiCarti", "#WLR", "#RageTypebeat"],
        "memphis_rap": ["#MemphisRap", "#Three6Mafia", "#Horrorcore", "#MemphisBeat"],
        "boom_bap": ["#BoomBap", "#ClassicHipHop", "#90sRap", "#GoldenEra", "#SampleBased"],
        "lo_fi_hip_hop": ["#LoFi", "#ChillBeats", "#StudyMusic", "#LoFiHipHop", "#RelaxingBeats"],
        "cloud_rap": ["#CloudRap", "#SadBoys", "#YungLean", "#Ethereal"],
        # Phonk variants
        "drift_phonk": ["#DriftPhonk", "#Cowbell", "#CarDrift", "#TikTokPhonk", "#GymMusic"],
        "brazilian_phonk": ["#BrazilianPhonk", "#Funk", "#GymTok", "#Aggressive", "#WorkoutMusic"],
        "house_phonk": ["#HousePhonk", "#ClubPhonk", "#DancePhonk"],
        "opium_phonk": ["#OpiumPhonk", "#DarkPhonk", "#Psychedelic"],
        # Electronic
        "wave": ["#Wave", "#WaveMusic", "#Emotional", "#Purple"],
        "hardwave": ["#Hardwave", "#DarkWave", "#AggressiveWave"],
        "dubstep": ["#Dubstep", "#BassDrop", "#Wobble", "#BassMusic", "#EDM"],
        "riddim": ["#Riddim", "#RiddimDubstep", "#Headbang", "#BassMusic"],
        "future_bass": ["#FutureBass", "#Flume", "#MelodicBass", "#EDM"],
        "house": ["#House", "#HouseMusic", "#DeepHouse", "#TechHouse"],
        "tech_house": ["#TechHouse", "#Ibiza", "#ClubMusic", "#Fisher"],
        "deep_house": ["#DeepHouse", "#Soulful", "#SunsetVibes", "#ChillHouse"],
        "techno": ["#Techno", "#BerlinTechno", "#DarkTechno", "#Warehouse"],
        "hardstyle": ["#Hardstyle", "#Defqon", "#HardDance", "#150BPM"],
        "drum_and_bass": ["#DrumAndBass", "#DnB", "#Jungle", "#LiquidDnB"],
        "jungle": ["#Jungle", "#AmenBreak", "#Breakbeat", "#90sRave"],
        "uk_garage": ["#UKGarage", "#2Step", "#Garage", "#UKG"],
        "jersey_club": ["#JerseyClub", "#BedSqueak", "#Bounce", "#ClubMusic"],
        # Ambient & Experimental
        "ambient": ["#Ambient", "#Atmospheric", "#Meditation", "#Relaxing"],
        "dark_ambient": ["#DarkAmbient", "#Horror", "#Cinematic", "#Drone"],
        "experimental": ["#Experimental", "#AvantGarde", "#Glitch", "#ArtMusic"],
        "industrial": ["#Industrial", "#Mechanical", "#NIN", "#Harsh"],
        "synthwave": ["#Synthwave", "#Retro", "#80s", "#Outrun", "#Neon"],
        "darksynth": ["#Darksynth", "#HorrorSynth", "#Cyberpunk", "#Perturbator"],
        "vaporwave": ["#Vaporwave", "#Aesthetic", "#Mallsoft", "#SlowedReverb"],
        # R&B & Soul
        "rnb": ["#RnB", "#RnBBeat", "#SmoothRnB", "#RnBTypebeat"],
        "alternative_rnb": ["#AlternativeRnB", "#TheWeeknd", "#DarkRnB", "#Moody"],
        "neo_soul": ["#NeoSoul", "#Soulful", "#Jazzy", "#Conscious"],
        "trapsoul": ["#Trapsoul", "#BrysonTiller", "#LateNight", "#Emotional"],
        # Caribbean & Reggae
        "reggae": ["#Reggae", "#Jamaica", "#OneDrop", "#Roots"],
        "dancehall": ["#Dancehall", "#Caribbean", "#Bashment", "#Riddim"],
        "afrobeats": ["#Afrobeats", "#African", "#BurnaBoy", "#Afro"],
        "amapiano": ["#Amapiano", "#SouthAfrican", "#LogDrum", "#Piano"],
        # Latin
        "reggaeton": ["#Reggaeton", "#Dembow", "#Latin", "#Perreo", "#BadBunny"],
        "latin_trap": ["#LatinTrap", "#TrapLatino", "#Spanish", "#UrbanLatino"],
        "corridos_tumbados": ["#CorridosTumbados", "#Mexican", "#Regional", "#NatanaelCano"],
        "funk_brasileiro": ["#FunkBrasileiro", "#Baile", "#FunkCarioca", "#Brazilian"],
        # Pop & Other
        "hyperpop": ["#Hyperpop", "#100Gecs", "#Glitchy", "#PC Music"],
        "pop": ["#Pop", "#PopBeat", "#Mainstream", "#Radio"],
        "indie": ["#Indie", "#Independent", "#Bedroom", "#Alternative"],
        "cinematic": ["#Cinematic", "#FilmScore", "#Epic", "#TrailerMusic", "#Orchestral"],
        "gaming": ["#Gaming", "#VideoGame", "#Twitch", "#Esports", "#8Bit"],
    }
    
    return youtube_tags.get(genre, ["#TypeBeat", "#BeatMaker", "#Producer", "#Music2026", "#NewMusic"])


# Get all available genres
@api_router.get("/genres")
async def get_all_genres():
    """Get all available genres organized by category"""
    genres = {
        "trap_hiphop": [
            {"id": "dark_trap", "name": "Dark Trap"},
            {"id": "hard_trap", "name": "Hard Trap"},
            {"id": "melodic_trap", "name": "Melodic Trap"},
            {"id": "drill", "name": "Drill"},
            {"id": "uk_drill", "name": "UK Drill"},
            {"id": "ny_drill", "name": "NY Drill"},
            {"id": "plugg", "name": "Plugg / Pluggnb"},
            {"id": "rage", "name": "Rage"},
            {"id": "memphis_rap", "name": "Memphis Rap"},
            {"id": "boom_bap", "name": "Boom Bap"},
            {"id": "lo_fi_hip_hop", "name": "Lo-Fi Hip Hop"},
            {"id": "cloud_rap", "name": "Cloud Rap"},
            {"id": "shadow_rap", "name": "Shadow Rap"},
        ],
        "phonk": [
            {"id": "phonk", "name": "Phonk"},
            {"id": "drift_phonk", "name": "Drift Phonk"},
            {"id": "brazilian_phonk", "name": "Brazilian Phonk"},
            {"id": "house_phonk", "name": "House Phonk"},
            {"id": "opium_phonk", "name": "Opium Phonk"},
        ],
        "electronic": [
            {"id": "wave", "name": "Wave"},
            {"id": "hardwave", "name": "Hardwave"},
            {"id": "dubstep", "name": "Dubstep"},
            {"id": "riddim", "name": "Riddim"},
            {"id": "future_bass", "name": "Future Bass"},
            {"id": "house", "name": "House"},
            {"id": "tech_house", "name": "Tech House"},
            {"id": "deep_house", "name": "Deep House"},
            {"id": "techno", "name": "Techno"},
            {"id": "hardstyle", "name": "Hardstyle"},
            {"id": "drum_and_bass", "name": "Drum & Bass"},
            {"id": "jungle", "name": "Jungle"},
            {"id": "uk_garage", "name": "UK Garage"},
            {"id": "jersey_club", "name": "Jersey Club"},
            {"id": "baltimore_club", "name": "Baltimore Club"},
        ],
        "ambient_experimental": [
            {"id": "ambient", "name": "Ambient"},
            {"id": "dark_ambient", "name": "Dark Ambient"},
            {"id": "experimental", "name": "Experimental"},
            {"id": "industrial", "name": "Industrial"},
            {"id": "synthwave", "name": "Synthwave"},
            {"id": "darksynth", "name": "Darksynth"},
            {"id": "vaporwave", "name": "Vaporwave"},
        ],
        "rnb_soul": [
            {"id": "rnb", "name": "R&B"},
            {"id": "alternative_rnb", "name": "Alternative R&B"},
            {"id": "neo_soul", "name": "Neo Soul"},
            {"id": "trapsoul", "name": "Trapsoul"},
        ],
        "caribbean": [
            {"id": "reggae", "name": "Reggae"},
            {"id": "dancehall", "name": "Dancehall"},
            {"id": "afrobeats", "name": "Afrobeats"},
            {"id": "amapiano", "name": "Amapiano"},
        ],
        "latin": [
            {"id": "reggaeton", "name": "Reggaeton"},
            {"id": "latin_trap", "name": "Latin Trap"},
            {"id": "corridos_tumbados", "name": "Corridos Tumbados"},
            {"id": "funk_brasileiro", "name": "Funk Brasileiro"},
        ],
        "other": [
            {"id": "hyperpop", "name": "Hyperpop"},
            {"id": "pop", "name": "Pop"},
            {"id": "indie", "name": "Indie"},
            {"id": "cinematic", "name": "Cinematic"},
            {"id": "gaming", "name": "Gaming"},
            {"id": "general", "name": "General"},
        ]
    }
    return genres


@api_router.post("/tags/trending")
async def get_trending_tags(request_data: TrendingTagsRequest, request: Request):
    """Get trending tags from SoundCloud and YouTube"""
    tags = {"soundcloud": [], "youtube": [], "combined": []}
    
    tasks = []
    if "soundcloud" in request_data.sources:
        tasks.append(("soundcloud", scrape_soundcloud_tags(request_data.genre)))
    if "youtube" in request_data.sources:
        tasks.append(("youtube", scrape_youtube_tags(request_data.genre)))
    
    for source, task in tasks:
        result = await task
        tags[source] = result
        tags["combined"].extend(result)
    
    tags["combined"] = list(set(tags["combined"]))[:30]
    
    # Log analytics
    user = await get_current_user(request)
    await log_analytics(
        user_id=user.user_id if user else None,
        event_type="tag_scraped",
        metadata={"genre": request_data.genre, "sources": request_data.sources}
    )
    
    return tags


# ========== PRESETS ==========

@api_router.post("/presets", response_model=SEOPreset)
async def create_preset(preset_data: SEOPresetCreate, request: Request):
    """Save SEO preset for authenticated user"""
    user = await require_auth(request)
    
    preset = SEOPreset(
        user_id=user.user_id,
        **preset_data.model_dump()
    )
    
    preset_dict = preset.model_dump()
    preset_dict["created_at"] = preset_dict["created_at"].isoformat()
    
    await db.seo_presets.insert_one(preset_dict)
    
    await log_analytics(
        user_id=user.user_id,
        event_type="preset_saved",
        metadata={"preset_name": preset_data.name}
    )
    
    return preset


@api_router.get("/presets", response_model=List[SEOPreset])
async def get_presets(request: Request):
    """Get all presets for authenticated user"""
    user = await require_auth(request)
    
    presets = await db.seo_presets.find(
        {"user_id": user.user_id},
        {"_id": 0}
    ).sort("created_at", -1).to_list(100)
    
    for preset in presets:
        if isinstance(preset.get("created_at"), str):
            preset["created_at"] = datetime.fromisoformat(preset["created_at"])
    
    return presets


@api_router.delete("/presets/{preset_id}")
async def delete_preset(preset_id: str, request: Request):
    """Delete a preset"""
    user = await require_auth(request)
    
    result = await db.seo_presets.delete_one({
        "preset_id": preset_id,
        "user_id": user.user_id
    })
    
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Preset not found")
    
    return {"message": "Preset deleted"}


# ========== ANALYTICS ==========

async def log_analytics(user_id: Optional[str], event_type: str, metadata: Dict[str, Any]):
    """Log analytics event"""
    event = AnalyticsEvent(
        user_id=user_id,
        event_type=event_type,
        metadata=metadata
    )
    event_dict = event.model_dump()
    event_dict["created_at"] = event_dict["created_at"].isoformat()
    await db.analytics_events.insert_one(event_dict)


@api_router.get("/analytics/stats")
async def get_analytics_stats(request: Request):
    """Get analytics statistics for authenticated user"""
    user = await require_auth(request)
    
    # Get counts for different event types
    pipeline = [
        {"$match": {"user_id": user.user_id}},
        {"$group": {"_id": "$event_type", "count": {"$sum": 1}}}
    ]
    
    results = await db.analytics_events.aggregate(pipeline).to_list(100)
    
    stats = {
        "total_generations": 0,
        "total_presets": 0,
        "total_tag_scrapes": 0,
        "recent_activity": []
    }
    
    for result in results:
        if result["_id"] == "seo_generation":
            stats["total_generations"] = result["count"]
        elif result["_id"] == "preset_saved":
            stats["total_presets"] = result["count"]
        elif result["_id"] == "tag_scraped":
            stats["total_tag_scrapes"] = result["count"]
    
    # Get recent activity
    recent = await db.analytics_events.find(
        {"user_id": user.user_id},
        {"_id": 0}
    ).sort("created_at", -1).limit(10).to_list(10)
    
    stats["recent_activity"] = recent
    
    return stats


@api_router.get("/analytics/global")
async def get_global_analytics():
    """Get global usage statistics (public endpoint for landing)"""
    total_generations = await db.analytics_events.count_documents({"event_type": "seo_generation"})
    total_users = await db.users.count_documents({})
    total_visits = await db.site_visits.count_documents({})
    
    return {
        "total_generations": total_generations,
        "total_users": total_users,
        "total_visits": total_visits,
        "genres_supported": 58
    }


# ========== VISIT TRACKING & EMAIL NOTIFICATIONS ==========

class VisitData(BaseModel):
    page: str
    referrer: Optional[str] = None
    user_agent: Optional[str] = None

async def send_visit_notification(visit_info: dict):
    """Send email notification for site visit (non-blocking)"""
    if not resend.api_key:
        logger.warning("RESEND_API_KEY not configured, skipping email notification")
        return
    
    try:
        html_content = f"""
        <div style="font-family: 'Courier New', monospace; background: #0a0a0a; color: #fff; padding: 30px; border: 2px solid #8B0000;">
            <h1 style="color: #ff0000; margin: 0 0 20px 0;">🔥 NEW VISITOR - BIG T MUSIC</h1>
            <div style="background: #1a1a1a; padding: 20px; border-left: 4px solid #8B0000;">
                <p style="margin: 10px 0;"><strong style="color: #ff4444;">PAGE:</strong> {visit_info.get('page', 'Unknown')}</p>
                <p style="margin: 10px 0;"><strong style="color: #ff4444;">TIME:</strong> {visit_info.get('timestamp', 'Unknown')}</p>
                <p style="margin: 10px 0;"><strong style="color: #ff4444;">IP:</strong> {visit_info.get('ip', 'Unknown')}</p>
                <p style="margin: 10px 0;"><strong style="color: #ff4444;">REFERRER:</strong> {visit_info.get('referrer', 'Direct')}</p>
                <p style="margin: 10px 0;"><strong style="color: #ff4444;">BROWSER:</strong> {visit_info.get('user_agent', 'Unknown')[:100]}...</p>
            </div>
            <p style="color: #666; margin-top: 20px; font-size: 12px;">[AUTOMATED_NOTIFICATION] - BIG T MUSIC SEO Dashboard</p>
        </div>
        """
        
        params = {
            "from": SENDER_EMAIL,
            "to": [NOTIFICATION_EMAIL],
            "subject": f"🔥 New Visitor on BIG T MUSIC - {visit_info.get('page', 'Home')}",
            "html": html_content
        }
        
        await asyncio.to_thread(resend.Emails.send, params)
        logger.info(f"Visit notification sent to {NOTIFICATION_EMAIL}")
    except Exception as e:
        logger.error(f"Failed to send visit notification: {e}")


@api_router.post("/track/visit")
async def track_visit(visit_data: VisitData, request: Request):
    """Track site visit and send email notification"""
    
    # Get visitor info
    client_ip = request.client.host if request.client else "Unknown"
    forwarded_for = request.headers.get("X-Forwarded-For", "")
    if forwarded_for:
        client_ip = forwarded_for.split(",")[0].strip()
    
    visitor_id = f"visitor_{uuid.uuid4().hex[:12]}"
    
    visit_info = {
        "visit_id": f"visit_{uuid.uuid4().hex[:12]}",
        "visitor_id": visitor_id,
        "page": visit_data.page,
        "referrer": visit_data.referrer or "Direct",
        "user_agent": visit_data.user_agent or request.headers.get("User-Agent", "Unknown"),
        "ip": client_ip,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "created_at": datetime.now(timezone.utc).isoformat()
    }
    
    # Store visit in database
    await db.site_visits.insert_one(visit_info)
    
    # Track active viewer
    await db.active_viewers.update_one(
        {"visitor_id": visitor_id},
        {
            "$set": {
                "visitor_id": visitor_id,
                "last_seen": datetime.now(timezone.utc),
                "page": visit_data.page,
                "ip": client_ip
            }
        },
        upsert=True
    )
    
    # Send email notification (non-blocking)
    asyncio.create_task(send_visit_notification(visit_info))
    
    return {"status": "tracked", "visit_id": visit_info["visit_id"], "visitor_id": visitor_id}


@api_router.post("/track/heartbeat")
async def heartbeat(request: Request):
    """Update visitor's last seen time to keep them in active count"""
    body = await request.json()
    visitor_id = body.get("visitor_id")
    
    if not visitor_id:
        return {"status": "no_visitor_id"}
    
    await db.active_viewers.update_one(
        {"visitor_id": visitor_id},
        {"$set": {"last_seen": datetime.now(timezone.utc)}},
        upsert=False
    )
    
    return {"status": "alive"}


@api_router.get("/track/active-viewers")
async def get_active_viewers():
    """Get count of active viewers (seen in last 60 seconds)"""
    cutoff_time = datetime.now(timezone.utc) - timedelta(seconds=60)
    
    # Clean up old viewers
    await db.active_viewers.delete_many({"last_seen": {"$lt": cutoff_time}})
    
    # Count active viewers
    count = await db.active_viewers.count_documents({})
    
    return {"active_viewers": max(count, 1)}  # At least 1 (current viewer)


# ========== HEALTH & ROOT ==========

@api_router.get("/")
async def root():
    return {"message": "BIG T MUSIC SEO API", "version": "1.0.0"}


@api_router.get("/health")
async def health_check():
    return {"status": "healthy", "timestamp": datetime.now(timezone.utc).isoformat()}


# Include router
app.include_router(api_router)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
