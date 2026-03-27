# BIG T MUSIC - Pro SEO Dashboard

## Original Problem Statement
Build a Pro Music SEO Dashboard for "BIG T MUSIC" - a dark trap/phonk music producer with:
- AI-powered SEO generator using Claude for Dark Trap, Phonk, Shadow Rap genres
- Audio file upload with automatic metadata + BPM/Key detection
- Google Social Auth for saving presets
- Analytics dashboard to track performance
- Hybrid data engine scraping SoundCloud and YouTube for trending tags
- One-click metadata generator with [square bracket] technical markers

## User Personas
1. **Music Producer (Primary)**: Creates dark trap, phonk, shadow rap beats. Needs optimized SEO for SoundCloud/YouTube.
2. **Beat Seller**: Uploads multiple tracks, needs quick metadata generation with professional formatting.

## Core Requirements (Static)
- [x] React + FastAPI + MongoDB stack
- [x] Emergent LLM Key for Claude integration
- [x] Emergent-managed Google OAuth
- [x] Dark horror theme with blood red accents
- [x] [TECHNICAL_MARKERS] in square brackets

## What's Been Implemented

### Phase 1 - MVP (March 27, 2026)
- **Landing Page**: Dark horror aesthetic with BIG T MUSIC branding
- **Google OAuth**: Emergent-managed authentication
- **SEO Generator**: Claude-powered AI generation for 3 genres
- **Trending Tags**: SoundCloud + YouTube scraper
- **Presets**: Save/load SEO configurations
- **Analytics**: Usage tracking dashboard
- **SoundCloud Player**: Bottom fixed player UI

### Phase 2 - Audio Upload Feature (March 27, 2026)
- **Audio File Upload**: MP3, WAV, FLAC, M4A support
- **Metadata Extraction**: Title, artist from ID3 tags via mutagen
- **Audio Analysis**: BPM detection via librosa beat tracking
- **Key Detection**: Musical key detection via chroma features
- **Genre Suggestion**: Auto-suggest genre based on BPM/energy
- **Editable Preview**: Review/edit extracted info before generation
- **Enhanced SEO**: BPM/Key included in generated metadata

## Tech Stack
- **Frontend**: React 19, TailwindCSS, Radix UI, lucide-react
- **Backend**: FastAPI, Motor (MongoDB async), httpx
- **Database**: MongoDB
- **AI**: Claude Sonnet 4.5 via Emergent LLM Key
- **Audio**: librosa, mutagen, soundfile

## API Endpoints
- `POST /api/track/analyze` - Upload & analyze audio file
- `POST /api/seo/generate` - Generate SEO with optional BPM/Key
- `POST /api/tags/trending` - Get trending tags
- `POST /api/auth/session` - OAuth session exchange
- `GET /api/auth/me` - Get current user
- `POST /api/presets` - Save preset
- `GET /api/presets` - List presets
- `GET /api/analytics/stats` - User analytics

## Prioritized Backlog

### P0 (Critical)
- [x] Audio upload with auto-analysis
- [x] BPM/Key detection
- [x] Enhanced SEO generation

### P1 (High)
- [ ] Batch upload (multiple tracks)
- [ ] SoundCloud profile stats integration
- [ ] Export presets to CSV

### P2 (Medium)
- [ ] Waveform visualization
- [ ] Beat grid display
- [ ] Competitor analysis dashboard

### P3 (Low)
- [ ] Playlist SEO optimizer
- [ ] AI-generated cover art suggestions
- [ ] Social media post generator

## Next Tasks
1. Add drag-and-drop file upload enhancement
2. Show audio waveform preview after upload
3. Add energy level indicator (detected from audio)
4. Implement batch upload for multiple tracks
