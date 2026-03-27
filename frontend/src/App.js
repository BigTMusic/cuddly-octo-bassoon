import { useState, useEffect, useCallback, createContext, useContext, useRef } from "react";
import "@/App.css";
import { BrowserRouter, Routes, Route, useNavigate, useLocation, Navigate } from "react-router-dom";
import axios from "axios";
import { 
  Wand2, Music, Youtube, Play, Pause, SkipForward, SkipBack, 
  Volume2, LogOut, User, Save, Trash2, TrendingUp, Hash,
  BarChart3, Loader2, Copy, Check, ExternalLink, Upload
} from "lucide-react";
import { Toaster, toast } from "sonner";

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

// Configure axios
axios.defaults.withCredentials = true;

// ========== AUTH CONTEXT ==========
const AuthContext = createContext(null);

export const useAuth = () => useContext(AuthContext);

const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  const checkAuth = useCallback(async () => {
    try {
      const response = await axios.get(`${API}/auth/me`);
      setUser(response.data);
    } catch (error) {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    // CRITICAL: If returning from OAuth callback, skip the /me check.
    // AuthCallback will exchange the session_id and establish the session first.
    if (window.location.hash?.includes('session_id=')) {
      setLoading(false);
      return;
    }
    checkAuth();
  }, [checkAuth]);

  const login = () => {
    // REMINDER: DO NOT HARDCODE THE URL, OR ADD ANY FALLBACKS OR REDIRECT URLS, THIS BREAKS THE AUTH
    const redirectUrl = window.location.origin + '/dashboard';
    window.location.href = `https://auth.emergentagent.com/?redirect=${encodeURIComponent(redirectUrl)}`;
  };

  const logout = async () => {
    try {
      await axios.post(`${API}/auth/logout`);
      setUser(null);
    } catch (error) {
      console.error('Logout error:', error);
    }
  };

  return (
    <AuthContext.Provider value={{ user, setUser, loading, login, logout, checkAuth }}>
      {children}
    </AuthContext.Provider>
  );
};

// ========== AUTH CALLBACK ==========
const AuthCallback = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const { setUser } = useAuth();
  const hasProcessed = useRef(false);

  useEffect(() => {
    if (hasProcessed.current) return;
    hasProcessed.current = true;

    const processAuth = async () => {
      const hash = location.hash;
      const sessionIdMatch = hash.match(/session_id=([^&]+)/);
      
      if (sessionIdMatch) {
        const sessionId = sessionIdMatch[1];
        try {
          const response = await axios.post(`${API}/auth/session`, { session_id: sessionId });
          setUser(response.data.user);
          navigate('/dashboard', { replace: true, state: { user: response.data.user } });
        } catch (error) {
          console.error('Auth error:', error);
          toast.error('Authentication failed');
          navigate('/', { replace: true });
        }
      } else {
        navigate('/', { replace: true });
      }
    };

    processAuth();
  }, [location, navigate, setUser]);

  return (
    <div className="min-h-screen bg-[#050505] flex items-center justify-center">
      <div className="text-center">
        <Loader2 className="w-12 h-12 text-red-600 animate-spin mx-auto" />
        <p className="text-zinc-400 mt-4 font-mono text-sm uppercase tracking-widest">
          [AUTHENTICATING...]
        </p>
      </div>
    </div>
  );
};

// ========== PROTECTED ROUTE ==========
const ProtectedRoute = ({ children }) => {
  const { user, loading } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();

  useEffect(() => {
    if (!loading && !user && !location.state?.user) {
      navigate('/', { replace: true });
    }
  }, [user, loading, location, navigate]);

  if (loading) {
    return (
      <div className="min-h-screen bg-[#050505] flex items-center justify-center">
        <Loader2 className="w-12 h-12 text-red-600 animate-spin" />
      </div>
    );
  }

  if (!user && !location.state?.user) {
    return null;
  }

  return children;
};

// ========== LANDING PAGE ==========
const LandingPage = () => {
  const { login, user } = useAuth();
  const navigate = useNavigate();
  const [globalStats, setGlobalStats] = useState({ total_generations: 0, total_users: 0 });
  const [activeViewers, setActiveViewers] = useState(1);
  const [visitorId, setVisitorId] = useState(null);

  useEffect(() => {
    if (user) {
      navigate('/dashboard', { replace: true });
    }
  }, [user, navigate]);

  useEffect(() => {
    const fetchStats = async () => {
      try {
        const response = await axios.get(`${API}/analytics/global`);
        setGlobalStats(response.data);
      } catch (error) {
        console.error('Stats fetch error:', error);
      }
    };
    fetchStats();
  }, []);

  // Track page visit and get visitor ID
  useEffect(() => {
    const trackVisit = async () => {
      try {
        const response = await axios.post(`${API}/track/visit`, {
          page: 'Landing Page',
          referrer: document.referrer || null,
          user_agent: navigator.userAgent
        });
        if (response.data.visitor_id) {
          setVisitorId(response.data.visitor_id);
        }
      } catch (error) {
        console.error('Visit tracking error:', error);
      }
    };
    trackVisit();
  }, []);

  // Heartbeat to keep active viewer count updated
  useEffect(() => {
    if (!visitorId) return;

    const heartbeat = async () => {
      try {
        await axios.post(`${API}/track/heartbeat`, { visitor_id: visitorId });
      } catch (error) {
        console.error('Heartbeat error:', error);
      }
    };

    // Send heartbeat every 30 seconds
    const interval = setInterval(heartbeat, 30000);
    return () => clearInterval(interval);
  }, [visitorId]);

  // Fetch active viewers count
  useEffect(() => {
    const fetchActiveViewers = async () => {
      try {
        const response = await axios.get(`${API}/track/active-viewers`);
        setActiveViewers(response.data.active_viewers);
      } catch (error) {
        console.error('Active viewers error:', error);
      }
    };

    fetchActiveViewers();
    // Update every 10 seconds
    const interval = setInterval(fetchActiveViewers, 10000);
    return () => clearInterval(interval);
  }, []);

  const backgroundImage = "https://customer-assets.emergentagent.com/job_soundcloud-seo-tool/artifacts/r701prbg_4d5cdeca-5579-4d81-93a3-84033ca92a2d.jpeg";

  return (
    <div 
      className="min-h-screen text-white overflow-hidden relative"
      style={{
        backgroundImage: `url(${backgroundImage})`,
        backgroundSize: 'cover',
        backgroundPosition: 'center',
        backgroundAttachment: 'fixed'
      }}
    >
      {/* Dark overlay for readability - reduced for more wallpaper visibility */}
      <div className="absolute inset-0 bg-gradient-to-b from-black/50 via-black/40 to-black/60 z-0" />
      
      {/* Content */}
      <div className="relative z-10">
        {/* Live Viewer Counter */}
        <div className="absolute top-4 right-4 flex items-center gap-2 bg-black/40 backdrop-blur-md border border-red-500/30 px-4 py-2 z-20">
          <div className="w-2 h-2 bg-green-500 rounded-full animate-pulse" />
          <span className="text-white font-mono text-sm">
            <span className="text-green-400 font-bold">{activeViewers}</span> viewing now
          </span>
        </div>

        {/* Blood Drip Hero */}
        <header className="relative py-20 px-6 border-b-4 border-red-900">
          <div className="absolute inset-0 bg-gradient-to-b from-red-950/30 to-transparent" />
          
          <div className="max-w-6xl mx-auto relative z-10">
            <div className="text-center mb-12">
              <h1 
                data-testid="landing-title"
                className="font-['Unbounded'] text-5xl md:text-7xl font-black uppercase tracking-tighter text-white mb-4"
                style={{ textShadow: '0 0 40px rgba(139, 0, 0, 0.6), 0 0 80px rgba(255, 100, 0, 0.4)' }}
              >
                BIG T MUSIC
            </h1>
            <p className="text-red-500 font-mono text-lg uppercase tracking-[0.3em]">
              [SEO_OPTIMIZER_PRO]
            </p>
          </div>

          <div className="max-w-3xl mx-auto text-center">
            <p className="text-zinc-400 font-mono text-lg mb-8 leading-relaxed">
              AI-powered SEO metadata generator for <span className="text-red-500">58+ genres</span> including
              <span className="text-red-500"> [TRAP]</span>, 
              <span className="text-red-500"> [PHONK]</span>, 
              <span className="text-red-500"> [DRILL]</span>, 
              <span className="text-red-500"> [EDM]</span> and more.
            </p>

            <button
              data-testid="login-button"
              onClick={login}
              className="bg-red-900/60 backdrop-blur-md hover:bg-red-700/40 text-white font-mono uppercase tracking-widest px-10 py-5 text-lg border border-red-500/50 hover:border-red-400 transition-all duration-300 shadow-[0_0_30px_rgba(139,0,0,0.4)] hover:shadow-[0_0_50px_rgba(255,0,0,0.6)] hover:scale-105"
            >
              [SIGN_IN_WITH_GOOGLE]
            </button>
          </div>

          {/* Stats */}
          <div className="grid grid-cols-2 md:grid-cols-3 gap-6 mt-16 max-w-4xl mx-auto">
            <div className="bg-black/50 backdrop-blur-md border border-red-900/40 p-6 text-center hover:bg-black/30 hover:backdrop-blur-sm transition-all duration-300 cursor-default group">
              <p className="font-['Unbounded'] text-4xl font-black text-white group-hover:text-red-400 transition-colors">{globalStats.total_generations}</p>
              <p className="text-zinc-400 font-mono text-xs uppercase tracking-widest mt-2">[SEO_GENERATED]</p>
            </div>
            <div className="bg-black/50 backdrop-blur-md border border-red-900/40 p-6 text-center hover:bg-black/30 hover:backdrop-blur-sm transition-all duration-300 cursor-default group">
              <p className="font-['Unbounded'] text-4xl font-black text-white group-hover:text-red-400 transition-colors">{globalStats.total_users}</p>
              <p className="text-zinc-400 font-mono text-xs uppercase tracking-widest mt-2">[PRODUCERS]</p>
            </div>
            <div className="bg-black/50 backdrop-blur-md border border-red-900/40 p-6 text-center col-span-2 md:col-span-1 hover:bg-black/30 hover:backdrop-blur-sm transition-all duration-300 cursor-default group">
              <p className="font-['Unbounded'] text-4xl font-black text-red-500 group-hover:text-orange-400 transition-colors">58+</p>
              <p className="text-zinc-400 font-mono text-xs uppercase tracking-widest mt-2">[GENRES]</p>
            </div>
          </div>
        </div>
      </header>

      {/* Features */}
      <section className="py-20 px-6">
        <div className="max-w-6xl mx-auto grid md:grid-cols-3 gap-8">
          <FeatureCard 
            icon={<Wand2 className="w-8 h-8" />}
            title="[AI_SEO_ENGINE]"
            description="Claude-powered metadata generation with genre-specific optimization"
          />
          <FeatureCard 
            icon={<Hash className="w-8 h-8" />}
            title="[TAG_SCRAPER]"
            description="Real-time trending tags from SoundCloud and YouTube"
          />
          <FeatureCard 
            icon={<BarChart3 className="w-8 h-8" />}
            title="[ANALYTICS]"
            description="Track your SEO performance and generation history"
          />
        </div>
      </section>

      {/* Social Links */}
      <footer className="py-12 px-6 border-t border-red-900/40">
        <div className="max-w-6xl mx-auto flex flex-wrap justify-center gap-6">
          <a
            href="https://on.soundcloud.com/ePyTU8jmTwTOA3sEDV"
            target="_blank"
            rel="noreferrer"
            data-testid="soundcloud-link"
            className="flex items-center gap-3 bg-black/80 backdrop-blur border border-orange-500/50 px-6 py-3 font-mono uppercase tracking-widest text-orange-500 hover:bg-orange-500/10 transition-all"
          >
            <Music className="w-5 h-5" />
            SoundCloud
          </a>
          <a
            href="https://youtube.com/@BigTDarkBeats"
            target="_blank"
            rel="noreferrer"
            data-testid="youtube-link"
            className="flex items-center gap-3 bg-black/80 backdrop-blur border border-red-500/50 px-6 py-3 font-mono uppercase tracking-widest text-red-500 hover:bg-red-500/10 transition-all"
          >
            <Youtube className="w-5 h-5" />
            YouTube
          </a>
        </div>
      </footer>
      </div>
    </div>
  );
};

const FeatureCard = ({ icon, title, description }) => (
  <div className="bg-black/40 backdrop-blur-md border-t-4 border-t-red-700/80 border border-red-900/40 p-8 hover:bg-black/20 hover:backdrop-blur-sm hover:border-red-500/60 transition-all duration-300 cursor-default group hover:scale-[1.02]">
    <div className="text-red-500 mb-4 group-hover:text-orange-400 transition-colors">{icon}</div>
    <h3 className="font-['Unbounded'] text-xl font-bold text-white uppercase mb-3 group-hover:text-red-400 transition-colors">{title}</h3>
    <p className="text-zinc-300 font-mono text-sm group-hover:text-white transition-colors">{description}</p>
  </div>
);

// ========== DASHBOARD ==========
const Dashboard = () => {
  const { user, logout } = useAuth();
  const location = useLocation();
  const currentUser = user || location.state?.user;
  
  const [activeTab, setActiveTab] = useState('generator');
  const [isPlaying, setIsPlaying] = useState(false);

  const backgroundImage = "https://customer-assets.emergentagent.com/job_soundcloud-seo-tool/artifacts/r701prbg_4d5cdeca-5579-4d81-93a3-84033ca92a2d.jpeg";

  return (
    <div 
      className="min-h-screen text-white pb-28 relative"
      style={{
        backgroundImage: `url(${backgroundImage})`,
        backgroundSize: 'cover',
        backgroundPosition: 'center',
        backgroundAttachment: 'fixed'
      }}
    >
      {/* Dark overlay */}
      <div className="absolute inset-0 bg-gradient-to-b from-black/70 via-black/60 to-black/70 z-0" />
      
      {/* Content */}
      <div className="relative z-10">
        {/* Header */}
        <header className="bg-black/50 backdrop-blur-xl border-b-2 border-red-900/60 sticky top-0 z-50 px-6 py-4">
          <div className="max-w-7xl mx-auto flex items-center justify-between">
            <div className="flex items-center gap-4">
              <h1 className="font-['Unbounded'] text-2xl font-black uppercase tracking-tighter text-white">
                BIG T
              </h1>
              <span className="text-red-500 font-mono text-xs uppercase tracking-widest hidden sm:block">
                [PRO_DASHBOARD]
              </span>
            </div>

            <div className="flex items-center gap-4">
              <div className="flex items-center gap-3 bg-black/50 backdrop-blur-md border border-zinc-800 px-4 py-2">
                {currentUser?.picture ? (
                  <img src={currentUser.picture} alt="" className="w-8 h-8 rounded-full" />
                ) : (
                  <User className="w-5 h-5 text-zinc-400" />
                )}
                <span className="text-zinc-300 font-mono text-sm hidden md:block">
                  {currentUser?.name || currentUser?.email}
                </span>
              </div>
              <button
                data-testid="logout-button"
                onClick={logout}
                className="bg-black/50 backdrop-blur-md hover:bg-red-900/30 text-red-500 p-2 border border-zinc-800 hover:border-red-500/50 transition-all"
              >
                <LogOut className="w-5 h-5" />
              </button>
            </div>
          </div>
        </header>

        {/* Tab Navigation */}
        <nav className="border-b border-zinc-800/50 px-6 bg-black/30 backdrop-blur-md">
          <div className="max-w-7xl mx-auto flex gap-1">
            {[
              { id: 'generator', label: '[SEO_GENERATOR]', icon: <Wand2 className="w-4 h-4" /> },
              { id: 'trending', label: '[TRENDING_TAGS]', icon: <TrendingUp className="w-4 h-4" /> },
              { id: 'presets', label: '[MY_PRESETS]', icon: <Save className="w-4 h-4" /> },
              { id: 'analytics', label: '[ANALYTICS]', icon: <BarChart3 className="w-4 h-4" /> },
            ].map(tab => (
              <button
                key={tab.id}
                data-testid={`tab-${tab.id}`}
                onClick={() => setActiveTab(tab.id)}
                className={`flex items-center gap-2 px-4 py-3 font-mono text-xs uppercase tracking-widest transition-all border-b-2 ${
                  activeTab === tab.id 
                    ? 'border-red-500 text-red-500 bg-red-500/10' 
                  : 'border-transparent text-zinc-500 hover:text-zinc-300'
              }`}
            >
              {tab.icon}
              <span className="hidden sm:inline">{tab.label}</span>
            </button>
          ))}
        </div>
      </nav>

      {/* Main Content */}
      <main className="max-w-7xl mx-auto px-6 py-8">
        {activeTab === 'generator' && <SEOGenerator />}
        {activeTab === 'trending' && <TrendingTags />}
        {activeTab === 'presets' && <Presets />}
        {activeTab === 'analytics' && <Analytics />}
      </main>

      {/* SoundCloud Player */}
      <SoundCloudPlayer isPlaying={isPlaying} setIsPlaying={setIsPlaying} />
      </div>
    </div>
  );
};

// ========== SEO GENERATOR ==========
const SEOGenerator = () => {
  const [trackTitle, setTrackTitle] = useState('');
  const [artist, setArtist] = useState('');
  const [genre, setGenre] = useState('dark_trap');
  const [bpm, setBpm] = useState('');
  const [musicalKey, setMusicalKey] = useState('');
  const [isGenerating, setIsGenerating] = useState(false);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [seoData, setSeoData] = useState(null);
  const [copied, setCopied] = useState({ title: false, description: false, tags: false });
  const [saveModalOpen, setSaveModalOpen] = useState(false);
  const [presetName, setPresetName] = useState('');
  const [uploadedFile, setUploadedFile] = useState(null);
  const [analysisComplete, setAnalysisComplete] = useState(false);
  const fileInputRef = useRef(null);

  const handleFileUpload = async (e) => {
    const file = e.target.files[0];
    if (!file) return;

    // Validate file type
    const allowedTypes = ['audio/mpeg', 'audio/wav', 'audio/flac', 'audio/mp4', 'audio/x-m4a', 'audio/aac', 'audio/ogg'];
    const allowedExtensions = ['.mp3', '.wav', '.flac', '.m4a', '.aac', '.ogg'];
    const fileExt = file.name.toLowerCase().substring(file.name.lastIndexOf('.'));
    
    if (!allowedTypes.includes(file.type) && !allowedExtensions.includes(fileExt)) {
      toast.error('[UNSUPPORTED_FORMAT] Use MP3, WAV, FLAC, or M4A');
      return;
    }

    setUploadedFile(file);
    setIsAnalyzing(true);
    setAnalysisComplete(false);
    setSeoData(null);

    try {
      const formData = new FormData();
      formData.append('file', file);

      const response = await axios.post(`${API}/track/analyze`, formData, {
        headers: { 'Content-Type': 'multipart/form-data' }
      });

      const analysis = response.data;
      
      // Populate form with extracted data
      if (analysis.title) setTrackTitle(analysis.title);
      if (analysis.artist) setArtist(analysis.artist);
      if (analysis.bpm) setBpm(String(analysis.bpm));
      if (analysis.key) setMusicalKey(analysis.key);
      if (analysis.detected_genre) setGenre(analysis.detected_genre);

      setAnalysisComplete(true);
      toast.success('[TRACK_ANALYZED] Review details below');
    } catch (error) {
      console.error('Analysis error:', error);
      toast.error('[ANALYSIS_FAILED] Try again or enter details manually');
      // Still allow manual entry
      const filename = file.name.replace(/\.[^/.]+$/, '').replace(/[-_]/g, ' ');
      setTrackTitle(filename);
    } finally {
      setIsAnalyzing(false);
    }
  };

  const handleGenerate = async (e) => {
    e.preventDefault();
    if (!trackTitle.trim()) {
      toast.error('Enter a track title');
      return;
    }

    setIsGenerating(true);
    setSeoData(null);

    try {
      const response = await axios.post(`${API}/seo/generate`, {
        track_title: trackTitle,
        genre: genre,
        bpm: bpm ? parseInt(bpm) : null,
        key: musicalKey || null,
        artist: artist || null
      });
      setSeoData(response.data);
      toast.success('[SEO_METADATA_GENERATED]');
    } catch (error) {
      console.error('Generation error:', error);
      toast.error('Generation failed. Try again.');
    } finally {
      setIsGenerating(false);
    }
  };

  const copyToClipboard = async (text, field) => {
    await navigator.clipboard.writeText(text);
    setCopied({ ...copied, [field]: true });
    toast.success(`[${field.toUpperCase()}_COPIED]`);
    setTimeout(() => setCopied({ ...copied, [field]: false }), 2000);
  };

  const handleSavePreset = async () => {
    if (!presetName.trim() || !seoData) return;

    try {
      await axios.post(`${API}/presets`, {
        name: presetName,
        track_title: trackTitle,
        genre: genre,
        generated_title: seoData.title,
        generated_description: seoData.description,
        generated_tags: seoData.tags
      });
      toast.success('[PRESET_SAVED]');
      setSaveModalOpen(false);
      setPresetName('');
    } catch (error) {
      toast.error('Failed to save preset');
    }
  };

  const clearForm = () => {
    setTrackTitle('');
    setArtist('');
    setBpm('');
    setMusicalKey('');
    setGenre('dark_trap');
    setUploadedFile(null);
    setAnalysisComplete(false);
    setSeoData(null);
    if (fileInputRef.current) fileInputRef.current.value = '';
  };

  return (
    <div className="grid lg:grid-cols-2 gap-8">
      {/* Input Panel */}
      <div className="bg-black/40 backdrop-blur-md border-t-4 border-t-red-700 border border-red-900/40 p-8 hover:bg-black/30 transition-all duration-300">
        <div className="flex items-center gap-4 mb-6">
          <div className="bg-red-900/30 backdrop-blur p-3">
            <Wand2 className="text-red-500 w-6 h-6" />
          </div>
          <div>
            <h2 className="font-['Unbounded'] text-xl font-bold uppercase">SEO Auto-Optimizer</h2>
            <p className="text-zinc-400 font-mono text-xs uppercase tracking-widest">
              [UPLOAD_TRACK_FOR_AUTO_ANALYSIS]
            </p>
          </div>
        </div>

        {/* File Upload Zone */}
        <div className="mb-6">
          <label className="block text-zinc-400 font-mono text-xs uppercase tracking-widest mb-2">
            [UPLOAD_AUDIO_FILE]
          </label>
          <div 
            className={`border-2 border-dashed ${uploadedFile ? 'border-red-600 bg-red-900/20' : 'border-zinc-700 hover:border-red-600/50 hover:bg-black/20'} p-6 text-center cursor-pointer transition-all backdrop-blur-sm`}
            onClick={() => fileInputRef.current?.click()}
            data-testid="file-upload-zone"
          >
            <input
              ref={fileInputRef}
              type="file"
              accept=".mp3,.wav,.flac,.m4a,.aac,.ogg,audio/*"
              onChange={handleFileUpload}
              className="hidden"
              data-testid="file-input"
            />
            {isAnalyzing ? (
              <div className="flex flex-col items-center">
                <Loader2 className="w-10 h-10 text-red-500 animate-spin mb-3" />
                <p className="text-red-500 font-mono text-sm uppercase tracking-widest animate-pulse">
                  [ANALYZING_TRACK...]
                </p>
                <p className="text-zinc-500 font-mono text-xs mt-2">Detecting BPM, Key, Metadata</p>
              </div>
            ) : uploadedFile ? (
              <div className="flex flex-col items-center">
                <Music className="w-10 h-10 text-red-500 mb-3" />
                <p className="text-white font-mono text-sm">{uploadedFile.name}</p>
                {analysisComplete && (
                  <p className="text-green-500 font-mono text-xs mt-2 uppercase">[ANALYSIS_COMPLETE]</p>
                )}
                <button
                  type="button"
                  onClick={(e) => { e.stopPropagation(); clearForm(); }}
                  className="text-zinc-500 hover:text-red-500 font-mono text-xs mt-3 uppercase"
                >
                  [CLEAR_&_UPLOAD_NEW]
                </button>
              </div>
            ) : (
              <div className="flex flex-col items-center">
                <Upload className="w-10 h-10 text-zinc-600 mb-3" />
                <p className="text-zinc-400 font-mono text-sm">[DROP_OR_CLICK_TO_UPLOAD]</p>
                <p className="text-zinc-600 font-mono text-xs mt-2">MP3, WAV, FLAC, M4A supported</p>
              </div>
            )}
          </div>
        </div>

        {/* Divider */}
        <div className="flex items-center gap-4 mb-6">
          <div className="flex-1 h-px bg-zinc-800"></div>
          <span className="text-zinc-600 font-mono text-xs">[OR_ENTER_MANUALLY]</span>
          <div className="flex-1 h-px bg-zinc-800"></div>
        </div>

        <form onSubmit={handleGenerate} className="space-y-4">
          {/* Track Title */}
          <div>
            <label className="block text-zinc-400 font-mono text-xs uppercase tracking-widest mb-2">
              [TRACK_TITLE] *
            </label>
            <input
              data-testid="track-title-input"
              type="text"
              value={trackTitle}
              onChange={(e) => setTrackTitle(e.target.value)}
              placeholder="e.g., Midnight Shadows"
              className="w-full bg-zinc-950 border border-zinc-800 focus:border-red-600 p-3 text-white font-mono focus:ring-1 focus:ring-red-600/50 transition-colors outline-none"
            />
          </div>

          {/* Artist */}
          <div>
            <label className="block text-zinc-400 font-mono text-xs uppercase tracking-widest mb-2">
              [ARTIST]
            </label>
            <input
              data-testid="artist-input"
              type="text"
              value={artist}
              onChange={(e) => setArtist(e.target.value)}
              placeholder="e.g., Big T"
              className="w-full bg-zinc-950 border border-zinc-800 focus:border-red-600 p-3 text-white font-mono focus:ring-1 focus:ring-red-600/50 transition-colors outline-none"
            />
          </div>

          {/* BPM and Key Row */}
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-zinc-400 font-mono text-xs uppercase tracking-widest mb-2">
                [BPM]
              </label>
              <input
                data-testid="bpm-input"
                type="number"
                value={bpm}
                onChange={(e) => setBpm(e.target.value)}
                placeholder="e.g., 140"
                min="60"
                max="200"
                className="w-full bg-zinc-950 border border-zinc-800 focus:border-red-600 p-3 text-white font-mono focus:ring-1 focus:ring-red-600/50 transition-colors outline-none"
              />
            </div>
            <div>
              <label className="block text-zinc-400 font-mono text-xs uppercase tracking-widest mb-2">
                [KEY]
              </label>
              <input
                data-testid="key-input"
                type="text"
                value={musicalKey}
                onChange={(e) => setMusicalKey(e.target.value)}
                placeholder="e.g., F Minor"
                className="w-full bg-zinc-950 border border-zinc-800 focus:border-red-600 p-3 text-white font-mono focus:ring-1 focus:ring-red-600/50 transition-colors outline-none"
              />
            </div>
          </div>

          {/* Genre */}
          <div>
            <label className="block text-zinc-400 font-mono text-xs uppercase tracking-widest mb-2">
              [GENRE_SELECT]
            </label>
            <select
              data-testid="genre-select"
              value={genre}
              onChange={(e) => setGenre(e.target.value)}
              className="w-full bg-zinc-950 border border-zinc-800 focus:border-red-600 p-3 text-white font-mono focus:ring-1 focus:ring-red-600/50 transition-colors outline-none"
            >
              <optgroup label="🎵 TRAP & HIP-HOP">
                <option value="dark_trap">Dark Trap</option>
                <option value="hard_trap">Hard Trap</option>
                <option value="melodic_trap">Melodic Trap</option>
                <option value="drill">Drill</option>
                <option value="uk_drill">UK Drill</option>
                <option value="ny_drill">NY Drill</option>
                <option value="plugg">Plugg / Pluggnb</option>
                <option value="rage">Rage</option>
                <option value="memphis_rap">Memphis Rap</option>
                <option value="boom_bap">Boom Bap</option>
                <option value="lo_fi_hip_hop">Lo-Fi Hip Hop</option>
                <option value="cloud_rap">Cloud Rap</option>
                <option value="shadow_rap">Shadow Rap</option>
              </optgroup>
              <optgroup label="🔊 PHONK">
                <option value="phonk">Phonk</option>
                <option value="drift_phonk">Drift Phonk</option>
                <option value="brazilian_phonk">Brazilian Phonk</option>
                <option value="house_phonk">House Phonk</option>
                <option value="opium_phonk">Opium Phonk</option>
              </optgroup>
              <optgroup label="⚡ ELECTRONIC">
                <option value="wave">Wave</option>
                <option value="hardwave">Hardwave</option>
                <option value="dubstep">Dubstep</option>
                <option value="riddim">Riddim</option>
                <option value="future_bass">Future Bass</option>
                <option value="house">House</option>
                <option value="tech_house">Tech House</option>
                <option value="deep_house">Deep House</option>
                <option value="techno">Techno</option>
                <option value="hardstyle">Hardstyle</option>
                <option value="drum_and_bass">Drum & Bass</option>
                <option value="jungle">Jungle</option>
                <option value="uk_garage">UK Garage</option>
                <option value="jersey_club">Jersey Club</option>
              </optgroup>
              <optgroup label="🌙 AMBIENT & EXPERIMENTAL">
                <option value="ambient">Ambient</option>
                <option value="dark_ambient">Dark Ambient</option>
                <option value="experimental">Experimental</option>
                <option value="industrial">Industrial</option>
                <option value="synthwave">Synthwave</option>
                <option value="darksynth">Darksynth</option>
                <option value="vaporwave">Vaporwave</option>
              </optgroup>
              <optgroup label="💜 R&B & SOUL">
                <option value="rnb">R&B</option>
                <option value="alternative_rnb">Alternative R&B</option>
                <option value="neo_soul">Neo Soul</option>
                <option value="trapsoul">Trapsoul</option>
              </optgroup>
              <optgroup label="🌴 CARIBBEAN">
                <option value="reggae">Reggae</option>
                <option value="dancehall">Dancehall</option>
                <option value="afrobeats">Afrobeats</option>
                <option value="amapiano">Amapiano</option>
              </optgroup>
              <optgroup label="🌎 LATIN">
                <option value="reggaeton">Reggaeton</option>
                <option value="latin_trap">Latin Trap</option>
                <option value="corridos_tumbados">Corridos Tumbados</option>
                <option value="funk_brasileiro">Funk Brasileiro</option>
              </optgroup>
              <optgroup label="🎮 OTHER">
                <option value="hyperpop">Hyperpop</option>
                <option value="pop">Pop</option>
                <option value="indie">Indie</option>
                <option value="cinematic">Cinematic</option>
                <option value="gaming">Gaming</option>
                <option value="general">General</option>
              </optgroup>
            </select>
          </div>

          <button
            data-testid="generate-button"
            type="submit"
            disabled={isGenerating || isAnalyzing}
            className="w-full bg-red-900/70 backdrop-blur hover:bg-red-700/60 disabled:bg-zinc-800/50 text-white font-mono uppercase tracking-widest py-5 border border-red-500/50 hover:border-red-400 disabled:border-zinc-700 transition-all shadow-[0_0_10px_rgba(139,0,0,0.4)] hover:shadow-[0_0_20px_rgba(255,0,0,0.6)] disabled:shadow-none flex items-center justify-center gap-3"
          >
            {isGenerating ? (
              <>
                <Loader2 className="w-5 h-5 animate-spin" />
                [GENERATING...]
              </>
            ) : (
              '[GENERATE_SEO_METADATA]'
            )}
          </button>
        </form>
      </div>

      {/* Output Panel */}
      <div className="bg-black/40 backdrop-blur-md border-t-4 border-t-red-700 border border-red-900/40 p-8 hover:bg-black/30 transition-all duration-300">
        <div className="flex items-center justify-between mb-6">
          <h2 className="font-['Unbounded'] text-xl font-bold uppercase">[OUTPUT_TERMINAL]</h2>
          {seoData && (
            <button
              data-testid="save-preset-button"
              onClick={() => setSaveModalOpen(true)}
              className="flex items-center gap-2 bg-black/40 backdrop-blur hover:bg-zinc-900/50 text-zinc-300 font-mono text-xs uppercase tracking-widest px-4 py-2 border border-zinc-700 transition-all"
            >
              <Save className="w-4 h-4" />
              [SAVE_PRESET]
            </button>
          )}
        </div>

        {!seoData && !isGenerating && (
          <div className="h-64 flex items-center justify-center border border-dashed border-zinc-700/50 bg-black/20">
            <div className="text-center">
              <Upload className="w-12 h-12 text-zinc-600 mx-auto mb-4" />
              <p className="text-zinc-500 font-mono text-sm uppercase tracking-widest">
                [UPLOAD_TRACK_OR_ENTER_DETAILS]
              </p>
              <p className="text-zinc-600 font-mono text-xs mt-2">
                Auto-detect BPM & Key from your audio
              </p>
            </div>
          </div>
        )}

        {isGenerating && (
          <div className="h-64 flex flex-col items-center justify-center border border-dashed border-red-900/40">
            <Loader2 className="w-12 h-12 text-red-500 animate-spin mb-4" />
            <p className="text-red-500 font-mono text-sm uppercase tracking-widest animate-pulse">
              [AI_PROCESSING...]
            </p>
          </div>
        )}

        {seoData && (
          <div className="space-y-6 animate-in fade-in duration-300">
            {/* Title */}
            <OutputBlock
              label="[SEO_TITLE]"
              content={seoData.title}
              copied={copied.title}
              onCopy={() => copyToClipboard(seoData.title, 'title')}
            />
            
            {/* Description */}
            <OutputBlock
              label="[SEO_DESCRIPTION]"
              content={seoData.description}
              copied={copied.description}
              onCopy={() => copyToClipboard(seoData.description, 'description')}
              multiline
            />
            
            {/* Tags */}
            <div className="p-4 bg-zinc-950 border border-zinc-800">
              <div className="flex items-center justify-between mb-2">
                <p className="text-red-500 font-mono text-xs uppercase tracking-widest">[TAG_CLOUD]</p>
                <button
                  data-testid="copy-tags-button"
                  onClick={() => copyToClipboard(seoData.tags.join(' '), 'tags')}
                  className="text-zinc-500 hover:text-white transition-colors"
                >
                  {copied.tags ? <Check className="w-4 h-4 text-green-500" /> : <Copy className="w-4 h-4" />}
                </button>
              </div>
              <div className="flex flex-wrap gap-2">
                {seoData.tags.map((tag, i) => (
                  <span
                    key={i}
                    className="bg-red-950/40 text-red-400 border border-red-900/50 px-2 py-1 text-xs font-mono"
                  >
                    {tag}
                  </span>
                ))}
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Save Modal */}
      {saveModalOpen && (
        <div className="fixed inset-0 bg-black/80 flex items-center justify-center z-50 p-4">
          <div className="bg-[#050505] border border-red-800 p-8 max-w-md w-full shadow-[0_0_30px_rgba(255,0,0,0.15)]">
            <h3 className="font-['Unbounded'] text-xl font-bold uppercase mb-6">[SAVE_PRESET]</h3>
            <input
              data-testid="preset-name-input"
              type="text"
              value={presetName}
              onChange={(e) => setPresetName(e.target.value)}
              placeholder="Preset name..."
              className="w-full bg-zinc-950 border border-zinc-800 focus:border-red-600 p-4 text-white font-mono mb-6 outline-none"
            />
            <div className="flex gap-4">
              <button
                data-testid="confirm-save-preset"
                onClick={handleSavePreset}
                className="flex-1 bg-red-900 hover:bg-red-700 text-white font-mono uppercase tracking-widest py-3 border border-red-500/50 transition-all"
              >
                [SAVE]
              </button>
              <button
                onClick={() => setSaveModalOpen(false)}
                className="flex-1 bg-transparent hover:bg-zinc-900 text-zinc-300 font-mono uppercase tracking-widest py-3 border border-zinc-700 transition-all"
              >
                [CANCEL]
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

const OutputBlock = ({ label, content, copied, onCopy, multiline }) => (
  <div className="p-4 bg-zinc-950 border border-zinc-800">
    <div className="flex items-center justify-between mb-2">
      <p className="text-red-500 font-mono text-xs uppercase tracking-widest">{label}</p>
      <button onClick={onCopy} className="text-zinc-500 hover:text-white transition-colors">
        {copied ? <Check className="w-4 h-4 text-green-500" /> : <Copy className="w-4 h-4" />}
      </button>
    </div>
    <p className={`text-zinc-200 font-mono text-sm ${multiline ? 'whitespace-pre-wrap' : ''}`}>
      {content}
    </p>
  </div>
);

// ========== TRENDING TAGS ==========
const TrendingTags = () => {
  const [genre, setGenre] = useState('dark_trap');
  const [sources, setSources] = useState(['soundcloud', 'youtube']);
  const [tags, setTags] = useState(null);
  const [isLoading, setIsLoading] = useState(false);

  const fetchTags = async () => {
    setIsLoading(true);
    try {
      const response = await axios.post(`${API}/tags/trending`, { genre, sources });
      setTags(response.data);
    } catch (error) {
      toast.error('Failed to fetch trending tags');
    } finally {
      setIsLoading(false);
    }
  };

  const copyAllTags = async () => {
    if (tags?.combined) {
      await navigator.clipboard.writeText(tags.combined.join(' '));
      toast.success('[ALL_TAGS_COPIED]');
    }
  };

  return (
    <div className="space-y-8">
      <div className="bg-black border-t-4 border-t-red-700 border border-red-900/40 p-8">
        <div className="flex items-center gap-4 mb-6">
          <TrendingUp className="text-red-500 w-6 h-6" />
          <h2 className="font-['Unbounded'] text-xl font-bold uppercase">[TRENDING_TAG_SCRAPER]</h2>
        </div>

        <div className="grid md:grid-cols-3 gap-4 mb-6">
          <select
            data-testid="trending-genre-select"
            value={genre}
            onChange={(e) => setGenre(e.target.value)}
            className="bg-zinc-950 border border-zinc-800 p-4 text-white font-mono outline-none col-span-2 md:col-span-1"
          >
            <optgroup label="🎵 TRAP & HIP-HOP">
              <option value="dark_trap">Dark Trap</option>
              <option value="hard_trap">Hard Trap</option>
              <option value="melodic_trap">Melodic Trap</option>
              <option value="drill">Drill</option>
              <option value="uk_drill">UK Drill</option>
              <option value="ny_drill">NY Drill</option>
              <option value="plugg">Plugg</option>
              <option value="rage">Rage</option>
              <option value="memphis_rap">Memphis Rap</option>
              <option value="boom_bap">Boom Bap</option>
              <option value="lo_fi_hip_hop">Lo-Fi Hip Hop</option>
              <option value="cloud_rap">Cloud Rap</option>
              <option value="shadow_rap">Shadow Rap</option>
            </optgroup>
            <optgroup label="🔊 PHONK">
              <option value="phonk">Phonk</option>
              <option value="drift_phonk">Drift Phonk</option>
              <option value="brazilian_phonk">Brazilian Phonk</option>
              <option value="house_phonk">House Phonk</option>
            </optgroup>
            <optgroup label="⚡ ELECTRONIC">
              <option value="dubstep">Dubstep</option>
              <option value="riddim">Riddim</option>
              <option value="future_bass">Future Bass</option>
              <option value="house">House</option>
              <option value="tech_house">Tech House</option>
              <option value="techno">Techno</option>
              <option value="drum_and_bass">Drum & Bass</option>
              <option value="hardstyle">Hardstyle</option>
            </optgroup>
            <optgroup label="🌙 AMBIENT & RETRO">
              <option value="ambient">Ambient</option>
              <option value="synthwave">Synthwave</option>
              <option value="darksynth">Darksynth</option>
              <option value="vaporwave">Vaporwave</option>
            </optgroup>
            <optgroup label="💜 R&B">
              <option value="rnb">R&B</option>
              <option value="trapsoul">Trapsoul</option>
            </optgroup>
            <optgroup label="🌴 CARIBBEAN & LATIN">
              <option value="afrobeats">Afrobeats</option>
              <option value="amapiano">Amapiano</option>
              <option value="reggaeton">Reggaeton</option>
              <option value="latin_trap">Latin Trap</option>
            </optgroup>
            <optgroup label="🎮 OTHER">
              <option value="hyperpop">Hyperpop</option>
              <option value="cinematic">Cinematic</option>
              <option value="gaming">Gaming</option>
            </optgroup>
          </select>

          <div className="flex items-center gap-4 col-span-2">
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={sources.includes('soundcloud')}
                onChange={(e) => {
                  if (e.target.checked) setSources([...sources, 'soundcloud']);
                  else setSources(sources.filter(s => s !== 'soundcloud'));
                }}
                className="accent-red-500"
              />
              <span className="text-zinc-300 font-mono text-sm">SoundCloud</span>
            </label>
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={sources.includes('youtube')}
                onChange={(e) => {
                  if (e.target.checked) setSources([...sources, 'youtube']);
                  else setSources(sources.filter(s => s !== 'youtube'));
                }}
                className="accent-red-500"
              />
              <span className="text-zinc-300 font-mono text-sm">YouTube</span>
            </label>
          </div>
        </div>

        <button
          data-testid="fetch-tags-button"
          onClick={fetchTags}
          disabled={isLoading || sources.length === 0}
          className="w-full bg-red-900 hover:bg-red-700 disabled:bg-zinc-800 text-white font-mono uppercase tracking-widest py-4 border border-red-500/50 transition-all flex items-center justify-center gap-3"
        >
          {isLoading ? (
            <>
              <Loader2 className="w-5 h-5 animate-spin" />
              [SCRAPING...]
            </>
          ) : (
            '[FETCH_TRENDING_TAGS]'
          )}
        </button>
      </div>

      {tags && (
        <div className="grid md:grid-cols-2 gap-8">
          {/* SoundCloud Tags */}
          {sources.includes('soundcloud') && (
            <TagSection
              title="[SOUNDCLOUD_TAGS]"
              tags={tags.soundcloud}
              color="orange"
            />
          )}
          
          {/* YouTube Tags */}
          {sources.includes('youtube') && (
            <TagSection
              title="[YOUTUBE_TAGS]"
              tags={tags.youtube}
              color="red"
            />
          )}

          {/* Combined */}
          <div className="md:col-span-2 bg-black border-t-4 border-t-red-700 border border-red-900/40 p-8">
            <div className="flex items-center justify-between mb-4">
              <h3 className="font-['Unbounded'] text-lg font-bold uppercase">[COMBINED_TAG_CLOUD]</h3>
              <button
                data-testid="copy-all-tags-button"
                onClick={copyAllTags}
                className="flex items-center gap-2 text-zinc-400 hover:text-white font-mono text-xs transition-colors"
              >
                <Copy className="w-4 h-4" />
                [COPY_ALL]
              </button>
            </div>
            <div className="flex flex-wrap gap-2">
              {tags.combined.map((tag, i) => (
                <span
                  key={i}
                  className="bg-red-950/40 text-red-400 border border-red-900/50 px-3 py-1 text-sm font-mono hover:bg-red-900/40 transition-colors cursor-pointer"
                  onClick={() => {
                    navigator.clipboard.writeText(tag);
                    toast.success(`[${tag}_COPIED]`);
                  }}
                >
                  {tag}
                </span>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

const TagSection = ({ title, tags, color }) => (
  <div className="bg-black border border-red-900/40 p-6">
    <h3 className="font-['Unbounded'] text-lg font-bold uppercase mb-4">{title}</h3>
    <div className="flex flex-wrap gap-2">
      {tags.map((tag, i) => (
        <span
          key={i}
          className={`${color === 'orange' ? 'bg-orange-950/40 text-orange-400 border-orange-900/50' : 'bg-red-950/40 text-red-400 border-red-900/50'} border px-2 py-1 text-xs font-mono`}
        >
          {tag}
        </span>
      ))}
    </div>
  </div>
);

// ========== PRESETS ==========
const Presets = () => {
  const [presets, setPresets] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [selectedPreset, setSelectedPreset] = useState(null);

  useEffect(() => {
    fetchPresets();
  }, []);

  const fetchPresets = async () => {
    try {
      const response = await axios.get(`${API}/presets`);
      setPresets(response.data);
    } catch (error) {
      toast.error('Failed to load presets');
    } finally {
      setIsLoading(false);
    }
  };

  const deletePreset = async (presetId) => {
    try {
      await axios.delete(`${API}/presets/${presetId}`);
      setPresets(presets.filter(p => p.preset_id !== presetId));
      toast.success('[PRESET_DELETED]');
    } catch (error) {
      toast.error('Failed to delete preset');
    }
  };

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-20">
        <Loader2 className="w-12 h-12 text-red-500 animate-spin" />
      </div>
    );
  }

  return (
    <div className="space-y-8">
      <div className="bg-black border-t-4 border-t-red-700 border border-red-900/40 p-8">
        <h2 className="font-['Unbounded'] text-xl font-bold uppercase mb-6">[SAVED_PRESETS]</h2>
        
        {presets.length === 0 ? (
          <div className="text-center py-12 border border-dashed border-zinc-800">
            <Save className="w-12 h-12 text-zinc-700 mx-auto mb-4" />
            <p className="text-zinc-500 font-mono text-sm">[NO_PRESETS_SAVED]</p>
          </div>
        ) : (
          <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
            {presets.map(preset => (
              <div
                key={preset.preset_id}
                className="bg-zinc-950 border border-zinc-800 p-4 hover:border-red-600/50 transition-all cursor-pointer"
                onClick={() => setSelectedPreset(preset)}
                data-testid={`preset-${preset.preset_id}`}
              >
                <div className="flex items-center justify-between mb-2">
                  <h3 className="font-mono font-bold text-white truncate">{preset.name}</h3>
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      deletePreset(preset.preset_id);
                    }}
                    className="text-zinc-500 hover:text-red-500 transition-colors"
                    data-testid={`delete-preset-${preset.preset_id}`}
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
                <p className="text-zinc-500 font-mono text-xs truncate">{preset.track_title}</p>
                <span className="inline-block mt-2 bg-red-950/40 text-red-400 border border-red-900/50 px-2 py-0.5 text-[10px] font-mono">
                  [{preset.genre.toUpperCase()}]
                </span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Preset Detail Modal */}
      {selectedPreset && (
        <div className="fixed inset-0 bg-black/80 flex items-center justify-center z-50 p-4 overflow-y-auto">
          <div className="bg-[#050505] border border-red-800 p-8 max-w-2xl w-full shadow-[0_0_30px_rgba(255,0,0,0.15)] my-8">
            <div className="flex items-center justify-between mb-6">
              <h3 className="font-['Unbounded'] text-xl font-bold uppercase">{selectedPreset.name}</h3>
              <button
                onClick={() => setSelectedPreset(null)}
                className="text-zinc-500 hover:text-white"
              >
                ✕
              </button>
            </div>
            
            <div className="space-y-4">
              <div className="p-4 bg-zinc-950 border border-zinc-800">
                <p className="text-red-500 font-mono text-xs uppercase tracking-widest mb-2">[TITLE]</p>
                <p className="text-white font-mono">{selectedPreset.generated_title}</p>
              </div>
              
              <div className="p-4 bg-zinc-950 border border-zinc-800">
                <p className="text-red-500 font-mono text-xs uppercase tracking-widest mb-2">[DESCRIPTION]</p>
                <p className="text-zinc-300 font-mono text-sm whitespace-pre-wrap">{selectedPreset.generated_description}</p>
              </div>
              
              <div className="p-4 bg-zinc-950 border border-zinc-800">
                <p className="text-red-500 font-mono text-xs uppercase tracking-widest mb-2">[TAGS]</p>
                <div className="flex flex-wrap gap-2">
                  {selectedPreset.generated_tags.map((tag, i) => (
                    <span key={i} className="bg-red-950/40 text-red-400 border border-red-900/50 px-2 py-1 text-xs font-mono">
                      {tag}
                    </span>
                  ))}
                </div>
              </div>
            </div>

            <button
              onClick={() => {
                const allContent = `${selectedPreset.generated_title}\n\n${selectedPreset.generated_description}\n\n${selectedPreset.generated_tags.join(' ')}`;
                navigator.clipboard.writeText(allContent);
                toast.success('[ALL_CONTENT_COPIED]');
              }}
              className="w-full mt-6 bg-red-900 hover:bg-red-700 text-white font-mono uppercase tracking-widest py-4 border border-red-500/50 transition-all"
            >
              [COPY_ALL_CONTENT]
            </button>
          </div>
        </div>
      )}
    </div>
  );
};

// ========== ANALYTICS ==========
const Analytics = () => {
  const [stats, setStats] = useState(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    fetchStats();
  }, []);

  const fetchStats = async () => {
    try {
      const response = await axios.get(`${API}/analytics/stats`);
      setStats(response.data);
    } catch (error) {
      toast.error('Failed to load analytics');
    } finally {
      setIsLoading(false);
    }
  };

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-20">
        <Loader2 className="w-12 h-12 text-red-500 animate-spin" />
      </div>
    );
  }

  return (
    <div className="space-y-8">
      {/* Stats Grid */}
      <div className="grid md:grid-cols-3 gap-6">
        <StatCard
          label="[TOTAL_GENERATIONS]"
          value={stats?.total_generations || 0}
          icon={<Wand2 className="w-6 h-6" />}
        />
        <StatCard
          label="[SAVED_PRESETS]"
          value={stats?.total_presets || 0}
          icon={<Save className="w-6 h-6" />}
        />
        <StatCard
          label="[TAG_SCRAPES]"
          value={stats?.total_tag_scrapes || 0}
          icon={<Hash className="w-6 h-6" />}
        />
      </div>

      {/* Recent Activity */}
      <div className="bg-black border-t-4 border-t-red-700 border border-red-900/40 p-8">
        <h2 className="font-['Unbounded'] text-xl font-bold uppercase mb-6">[RECENT_ACTIVITY]</h2>
        
        {!stats?.recent_activity?.length ? (
          <div className="text-center py-8 border border-dashed border-zinc-800">
            <p className="text-zinc-500 font-mono text-sm">[NO_ACTIVITY_YET]</p>
          </div>
        ) : (
          <div className="space-y-4">
            {stats.recent_activity.map((event, i) => (
              <div key={i} className="flex items-center gap-4 p-4 bg-zinc-950 border border-zinc-800">
                <div className="bg-red-900/20 p-2">
                  {event.event_type === 'seo_generation' && <Wand2 className="w-5 h-5 text-red-500" />}
                  {event.event_type === 'preset_saved' && <Save className="w-5 h-5 text-red-500" />}
                  {event.event_type === 'tag_scraped' && <Hash className="w-5 h-5 text-red-500" />}
                </div>
                <div className="flex-1">
                  <p className="text-white font-mono text-sm">
                    [{event.event_type.toUpperCase().replace('_', ' ')}]
                  </p>
                  <p className="text-zinc-500 font-mono text-xs">
                    {new Date(event.created_at).toLocaleString()}
                  </p>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};

const StatCard = ({ label, value, icon }) => (
  <div className="bg-black border-t-4 border-t-red-700 border border-red-900/40 p-6 text-center">
    <div className="text-red-500 mb-3 flex justify-center">{icon}</div>
    <p className="font-['Unbounded'] text-4xl font-black text-white">{value}</p>
    <p className="text-zinc-500 font-mono text-xs uppercase tracking-widest mt-2">{label}</p>
  </div>
);

// ========== SOUNDCLOUD PLAYER ==========
const SoundCloudPlayer = ({ isPlaying, setIsPlaying }) => {
  return (
    <footer className="fixed bottom-0 left-0 right-0 bg-[#050505]/95 backdrop-blur-xl border-t-2 border-red-900/60 z-[60]">
      <div className="max-w-7xl mx-auto px-6 py-4 flex items-center justify-between">
        {/* Track Info */}
        <div className="flex items-center gap-4 w-1/3">
          <div className="w-12 h-12 bg-gradient-to-tr from-red-600 to-black flex items-center justify-center shadow-lg">
            <Music className="w-6 h-6 text-white" />
          </div>
          <div className="hidden sm:block">
            <p className="font-['Unbounded'] text-sm font-bold uppercase tracking-tighter text-white">Big T Dark Beats</p>
            <p className="text-red-500 font-mono text-[10px] uppercase tracking-[0.2em]">[LIVE_PRODUCTION]</p>
          </div>
        </div>

        {/* Controls */}
        <div className="flex items-center gap-6 w-1/3 justify-center">
          <SkipBack className="w-5 h-5 text-zinc-500 hover:text-white cursor-pointer transition-colors" />
          <button
            data-testid="player-play-button"
            onClick={() => setIsPlaying(!isPlaying)}
            className="bg-white p-3 hover:scale-110 transition-transform shadow-xl"
          >
            {isPlaying ? (
              <Pause className="w-5 h-5 text-black" fill="black" />
            ) : (
              <Play className="w-5 h-5 text-black ml-0.5" fill="black" />
            )}
          </button>
          <SkipForward className="w-5 h-5 text-zinc-500 hover:text-white cursor-pointer transition-colors" />
        </div>

        {/* Volume & Links */}
        <div className="flex items-center justify-end gap-4 w-1/3">
          <Volume2 className="w-5 h-5 text-zinc-500 hidden sm:block" />
          <div className="w-20 h-1 bg-zinc-800 hidden sm:block">
            <div className="w-3/4 h-full bg-red-600 shadow-[0_0_10px_rgba(255,0,0,0.5)]" />
          </div>
          <a
            href="https://on.soundcloud.com/ePyTU8jmTwTOA3sEDV"
            target="_blank"
            rel="noreferrer"
            data-testid="player-profile-link"
            className="flex items-center gap-2 text-xs font-mono uppercase tracking-widest text-white hover:text-red-500 transition-colors border border-zinc-800 px-3 py-1"
          >
            <ExternalLink className="w-4 h-4" />
            <span className="hidden sm:inline">[PROFILE]</span>
          </a>
        </div>
      </div>
    </footer>
  );
};

// ========== APP ROUTER ==========
function AppRouter() {
  const location = useLocation();
  
  // Check URL fragment for session_id BEFORE routing
  if (location.hash?.includes('session_id=')) {
    return <AuthCallback />;
  }
  
  return (
    <Routes>
      <Route path="/" element={<LandingPage />} />
      <Route 
        path="/dashboard" 
        element={
          <ProtectedRoute>
            <Dashboard />
          </ProtectedRoute>
        } 
      />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

// ========== MAIN APP ==========
function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Toaster 
          position="top-right" 
          toastOptions={{
            style: {
              background: '#0a0a0a',
              border: '1px solid rgba(139, 0, 0, 0.4)',
              color: '#fff',
              fontFamily: 'JetBrains Mono, monospace',
              fontSize: '12px',
              textTransform: 'uppercase',
              letterSpacing: '0.1em'
            }
          }}
        />
        <AppRouter />
      </AuthProvider>
    </BrowserRouter>
  );
}

export default App;
