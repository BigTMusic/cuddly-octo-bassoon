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
    """Suggest genre based on audio characteristics"""
    if bpm is None:
        return "dark_trap"  # Default
    
    # Phonk typically 130-160 BPM with high energy
    if 125 <= bpm <= 165 and energy == "high":
        return "phonk"
    # Dark trap typically 130-150 BPM
    elif 125 <= bpm <= 155:
        return "dark_trap"
    # Shadow rap typically slower, 80-120 BPM
    elif 75 <= bpm <= 125:
        return "shadow_rap"
    else:
        return "dark_trap"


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
- [UNDERGROUND] raw, unpolished authenticity"""
}


@api_router.post("/seo/generate")
async def generate_seo(request_data: SEOGenerateRequest, request: Request):
    """Generate SEO metadata using Claude AI"""
    from emergentintegrations.llm.chat import LlmChat, UserMessage
    
    genre_context = GENRE_PROMPTS.get(request_data.genre, GENRE_PROMPTS["dark_trap"])
    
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
    # YouTube API would require credentials, so we use known trending tags
    youtube_tags = {
        "dark_trap": ["#TypeBeat", "#FreeForProfit", "#DarkBeat", "#TrapBeat2026", "#ProducerLife", "#BeatMaker", "#StudioVibes"],
        "phonk": ["#PhonkTypebeat", "#DriftEdit", "#CarEdit", "#PhonkMusic2026", "#MemphisRap", "#HousephonK", "#BrazilianPhonk"],
        "shadow_rap": ["#UndergroundTypebeat", "#DarkRap", "#CloudRap", "#ExperimentalRap", "#LoFiBeat", "#ChillBeat"]
    }
    
    return youtube_tags.get(genre, youtube_tags["dark_trap"])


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
    
    return {
        "total_generations": total_generations,
        "total_users": total_users,
        "genres_supported": ["Dark Trap", "Phonk", "Shadow Rap"]
    }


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
