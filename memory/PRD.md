# BIG T MUSIC - Pro SEO Dashboard

## Original Problem Statement
Build a Pro Music SEO Dashboard for "BIG T MUSIC" - a dark trap/phonk music producer with:
- AI-powered SEO generator using Claude for ALL genres (58+ supported)
- Audio file upload with automatic metadata + BPM/Key detection
- Google Social Auth for saving presets
- Analytics dashboard to track performance
- Hybrid data engine scraping SoundCloud and YouTube for trending tags
- One-click metadata generator with [square bracket] technical markers
- **Email notifications for site visits**
- **Custom PRIMAL ASCENSION background**

## Contact
- **Notification Email**: lairtyler22@gmail.com (receives visit alerts)

## User Personas
1. **Music Producer (Primary)**: Creates beats across multiple genres. Needs optimized SEO for SoundCloud/YouTube.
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
- **SEO Generator**: Claude-powered AI generation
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

### Phase 3 - 58+ Genres Support (March 27, 2026)
- **Genre Categories**:
  - Trap & Hip-Hop (13): Dark Trap, Hard Trap, Melodic Trap, Drill, UK Drill, NY Drill, Plugg, Rage, Memphis Rap, Boom Bap, Lo-Fi Hip Hop, Cloud Rap, Shadow Rap
  - Phonk (5): Phonk, Drift Phonk, Brazilian Phonk, House Phonk, Opium Phonk
  - Electronic (15): Wave, Hardwave, Dubstep, Riddim, Future Bass, House, Tech House, Deep House, Techno, Hardstyle, Drum & Bass, Jungle, UK Garage, Jersey Club, Baltimore Club
  - Ambient & Experimental (7): Ambient, Dark Ambient, Experimental, Industrial, Synthwave, Darksynth, Vaporwave
  - R&B & Soul (4): R&B, Alternative R&B, Neo Soul, Trapsoul
  - Caribbean (4): Reggae, Dancehall, Afrobeats, Amapiano
  - Latin (4): Reggaeton, Latin Trap, Corridos Tumbados, Funk Brasileiro
  - Other (6): Hyperpop, Pop, Indie, Cinematic, Gaming, General
- **Genre-Specific AI Prompts**: Each genre has tailored SEO optimization
- **Dynamic Genre Detection**: Auto-suggests genre based on BPM and energy level
- **Adaptive SEO**: Unknown genres get dynamic prompt generation

## Tech Stack
- **Frontend**: React 19, TailwindCSS, Radix UI, lucide-react
- **Backend**: FastAPI, Motor (MongoDB async), httpx
- **Database**: MongoDB
- **AI**: Claude Sonnet 4.5 via Emergent LLM Key
- **Audio**: librosa, mutagen, soundfile

## API Endpoints
- `GET /api/genres` - Get all 58+ genres by category
- `POST /api/track/analyze` - Upload & analyze audio file
- `POST /api/seo/generate` - Generate SEO with optional BPM/Key
- `POST /api/tags/trending` - Get trending tags for any genre
- `POST /api/auth/session` - OAuth session exchange
- `GET /api/auth/me` - Get current user
- `POST /api/presets` - Save preset
- `GET /api/presets` - List presets
- `GET /api/analytics/stats` - User analytics

## Prioritized Backlog

### P0 (Critical) - DONE
- [x] Audio upload with auto-analysis
- [x] BPM/Key detection
- [x] 58+ genres support
- [x] Genre-specific SEO prompts

### P1 (High)
- [ ] Batch upload (multiple tracks)
- [ ] Custom genre creation
- [ ] SoundCloud profile stats integration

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
2. Implement batch upload for multiple tracks
3. Add custom genre input field
