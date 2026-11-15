import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { useProjectStore } from '../store/useProjectStore';
import ThemeToggle from '../components/ThemeToggle';
import { KeyRound, Mail, ShieldCheck, User, AlertCircle, CheckCircle, ArrowRight, Cpu, Zap, Activity } from 'lucide-react';
 
export default function LoginPage() {
  const navigate = useNavigate();
  const currentUser = useProjectStore((state) => state.currentUser);
  const login = useProjectStore((state) => state.login);
  const signup = useProjectStore((state) => state.signup);
  const forgotPassword = useProjectStore((state) => state.forgotPassword);
  
  useEffect(() => {
    if (currentUser) {
      navigate('/');
    }
  }, [currentUser, navigate]);

  const [isSignup, setIsSignup] = useState(false);
  const [isForgotPassword, setIsForgotPassword] = useState(false);
  
  const [fullName, setFullName] = useState('');
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [identity, setIdentity] = useState('');
  
  const [errorMsg, setErrorMsg] = useState('');
  const [successMsg, setSuccessMsg] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setErrorMsg('');
    setSuccessMsg('');
    setLoading(true);

    if (isSignup) {
      if (!fullName || !username || !email || !password) {
        setErrorMsg("All fields are required.");
        setLoading(false);
        return;
      }
      const res = await signup(fullName, username, email, password);
      if (res.success) {
        navigate('/');
      } else {
        setErrorMsg(res.error);
      }
    } else {
      if (!identity || !password) {
        setErrorMsg("Credentials and password are required.");
        setLoading(false);
        return;
      }
      const res = await login(identity, password);
      if (res.success) {
        navigate('/');
      } else {
        setErrorMsg(res.error);
      }
    }
    setLoading(false);
  };

  const handleForgotPasswordSubmit = async (e) => {
    e.preventDefault();
    setErrorMsg('');
    setSuccessMsg('');
    setLoading(true);

    if (!email) {
      setErrorMsg("Email address is required.");
      setLoading(false);
      return;
    }

    const res = await forgotPassword(email);
    if (res.success) {
      setSuccessMsg(res.message);
    } else {
      setErrorMsg(res.error);
    }
    setLoading(false);
  };

  const toggleMode = (signupMode) => {
    setErrorMsg('');
    setSuccessMsg('');
    setIsSignup(signupMode);
    setIsForgotPassword(false);
  };

  return (
    <div className="auth-shell min-h-screen text-zinc-100 flex font-body bg-brand-dark-bg relative overflow-hidden">
      <div className="absolute top-5 right-5 z-30"><ThemeToggle /></div>

      {/* Ambient GenesisFX "Blurred" Glowing Spheres in Background */}
      <div className="absolute -top-24 right-1/4 w-96 h-96 rounded-full ambient-glow-blur bg-gradient-to-br from-[#FF5B99] via-[#A855F7] to-[#6366F1] opacity-30 pointer-events-none"></div>
      <div className="absolute -bottom-24 right-10 w-96 h-96 rounded-full ambient-glow-blur bg-gradient-to-tr from-[#6366F1] via-[#8283FD] to-[#5bb8fe] opacity-25 pointer-events-none"></div>

      {/* Left Pane - Stitch + Nanobanana ML Hero Showcase */}
      <div className="login-hero-pane hidden lg:flex w-1/2 relative items-center justify-center overflow-hidden p-12 border-r border-brand-dark-border">
        {/* Full-bleed Nanobanana generated ML artwork */}
        <div 
          className="absolute inset-0 w-full h-full bg-cover bg-center transition-transform duration-700 hover:scale-105"
          style={{ backgroundImage: "url('/aidso-hero.jpg')" }}
        >
          {/* Saturated gradient overlay for maximum readability and visual depth */}
          <div className="absolute inset-0 bg-gradient-to-t from-brand-dark-bg via-brand-dark-bg/75 to-transparent"></div>
          <div className="absolute inset-0 bg-violet-950/20 mix-blend-color"></div>
        </div>

        {/* Ambient aura glow */}
        <div className="absolute top-1/4 left-1/4 w-[28rem] h-[28rem] bg-brand-primary/20 rounded-full blur-[120px] pointer-events-none"></div>

        <div className="relative z-10 max-w-lg space-y-8">
          {/* Logo badge */}
          <div className="flex items-center gap-3">
            <div className="glass-logo w-12 h-12 rounded-2xl flex items-center justify-center font-display font-black text-xl tracking-tight text-white shadow-[0_0_25px_rgba(139,92,246,0.5)]">
              ADS
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="font-display font-extrabold text-2xl tracking-tight text-white">
                  ADS
                </span>
                <span className="text-[10px] uppercase font-mono tracking-widest text-violet-300 font-bold px-2 py-0.5 rounded-full bg-brand-primary/15 border border-brand-primary/30">
                  v4.19
                </span>
              </div>
              <span className="text-xs text-violet-300 font-medium tracking-wide">Automated Data Science Platform</span>
            </div>
          </div>

          <div className="space-y-4">
            <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-brand-primary/15 border border-brand-primary/30 text-xs font-semibold text-violet-200 backdrop-blur-md">
              <span className="genesis-beacon"></span>
              <span>Autonomous AI Platform</span>
            </div>

            <h2 className="text-4xl sm:text-5xl font-display font-extrabold text-white leading-tight">
              Turn Raw Data into <span className="bg-gradient-to-r from-violet-300 via-indigo-200 to-pink-400 bg-clip-text text-transparent">Explainable AI.</span>
            </h2>

            <p className="text-zinc-200 leading-relaxed text-sm backdrop-blur-sm bg-black/20 p-3 rounded-xl border border-white/5">
              ADS is an automated, zero-trust workspace for modern data science. Profile distributions, engineer calculated transformations, run isolated Optuna HPO, and deploy containerized models with audited telemetry.
            </p>
          </div>

          {/* Value Props / Stats Pill Grid */}
          <div className="pt-2 grid grid-cols-2 gap-3.5 font-mono">
            <div className="bg-brand-dark-surface/90 backdrop-blur-md p-4 rounded-2xl border border-brand-dark-border shadow-lg">
              <div className="flex items-center gap-2 text-violet-300 text-xs font-bold mb-1">
                <ShieldCheck className="w-4 h-4 text-brand-primary" />
                <span>Isolated Sandbox</span>
              </div>
              <p className="text-xs text-zinc-300">Docker non-root execution</p>
            </div>

            <div className="bg-brand-dark-surface/90 backdrop-blur-md p-4 rounded-2xl border border-brand-dark-border shadow-lg">
              <div className="flex items-center gap-2 text-violet-300 text-xs font-bold mb-1">
                <Cpu className="w-4 h-4 text-brand-primary" />
                <span>Multi-Model HPO</span>
              </div>
              <p className="text-xs text-zinc-300">Optuna validation search</p>
            </div>

            <div className="bg-brand-dark-surface/90 backdrop-blur-md p-4 rounded-2xl border border-brand-dark-border shadow-lg">
              <div className="flex items-center gap-2 text-violet-300 text-xs font-bold mb-1">
                <Zap className="w-4 h-4 text-brand-primary" />
                <span>Live Serving</span>
              </div>
              <p className="text-xs text-zinc-300">Real-time REST endpoints</p>
            </div>

            <div className="bg-brand-dark-surface/90 backdrop-blur-md p-4 rounded-2xl border border-brand-dark-border shadow-lg">
              <div className="flex items-center gap-2 text-violet-300 text-xs font-bold mb-1">
                <Activity className="w-4 h-4 text-brand-primary" />
                <span>Explainability</span>
              </div>
              <p className="text-xs text-zinc-300">SHAP & telemetry auditing</p>
            </div>
          </div>
        </div>
      </div>

      {/* Right Pane - Form Card */}
      <div className="w-full lg:w-1/2 flex items-center justify-center px-4 py-16 sm:p-8 relative">
        <div className="auth-panel w-full max-w-md space-y-6 p-6 sm:p-9 rounded-3xl border border-brand-dark-border shadow-[0_20px_60px_rgba(0,0,0,0.5)] backdrop-blur-xl">
          {/* Top Form Header */}
          <div className="space-y-2 text-center lg:text-left">
            <h3 className="text-2xl sm:text-3xl font-display font-extrabold text-white tracking-tight">
              {isForgotPassword 
                ? 'Reset Password' 
                : isSignup 
                  ? 'Operator Registration' 
                  : 'Operator Authentication'}
            </h3>
            <p className="text-xs sm:text-sm text-zinc-400">
              {isForgotPassword
                ? 'Enter your registered email to receive reset instructions'
                : isSignup 
                  ? 'Register authorized credentials to initialize your workspace' 
                  : 'Provide authorized credentials to access workspace instances'}
            </p>
          </div>

          {/* Mode Switcher Pills */}
          {!isForgotPassword && (
            <div className="flex rounded-full p-1 bg-brand-dark-card border border-brand-dark-border">
              <button
                type="button"
                onClick={() => toggleMode(false)}
                className={`flex-1 py-2 text-xs font-bold rounded-full transition-all cursor-pointer ${
                  !isSignup 
                    ? 'btn-genesis-primary text-white shadow-[0_0_15px_rgba(139,92,246,0.4)]' 
                    : 'text-zinc-400 hover:text-white'
                }`}
              >
                Sign In
              </button>
              <button
                type="button"
                onClick={() => toggleMode(true)}
                className={`flex-1 py-2 text-xs font-bold rounded-full transition-all cursor-pointer ${
                  isSignup 
                    ? 'btn-genesis-primary text-white shadow-[0_0_15px_rgba(139,92,246,0.4)]' 
                    : 'text-zinc-400 hover:text-white'
                }`}
              >
                Create Account
              </button>
            </div>
          )}

          {/* Feedback Messages */}
          {errorMsg && (
            <div className="bg-red-500/10 border border-red-500/30 text-red-300 p-3.5 rounded-2xl text-xs flex gap-2.5 items-center">
              <AlertCircle className="w-4 h-4 text-red-400 flex-shrink-0" />
              <span>{errorMsg}</span>
            </div>
          )}

          {successMsg && (
            <div className="bg-brand-primary/10 border border-brand-primary/30 text-violet-300 p-3.5 rounded-2xl text-xs flex gap-2.5 items-center">
              <CheckCircle className="w-4 h-4 text-brand-primary flex-shrink-0" />
              <span>{successMsg}</span>
            </div>
          )}

          {isForgotPassword ? (
            /* Forgot Password Form */
            <form onSubmit={handleForgotPasswordSubmit} className="space-y-4">
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-zinc-300">Email Address</label>
                <div className="relative">
                  <Mail className="absolute left-4 top-3.5 w-4 h-4 text-zinc-500" />
                  <input
                    type="email"
                    id="forgot-email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="w-full bg-brand-dark-surface border border-brand-dark-border focus:border-brand-primary focus:ring-2 focus:ring-brand-primary/20 outline-none py-3 pl-11 pr-4 rounded-xl text-sm font-medium transition-all"
                    placeholder="name@company.com"
                    required
                  />
                </div>
              </div>

              <button
                type="submit"
                id="forgot-submit"
                disabled={loading}
                className="w-full btn-genesis-primary py-3 rounded-full text-sm font-bold flex items-center justify-center gap-2 disabled:opacity-60 cursor-pointer"
              >
                {loading ? 'Sending...' : 'Send Reset Instructions'}
              </button>

              <div className="text-center text-xs text-zinc-400 pt-2">
                <button
                  type="button"
                  onClick={() => { setIsForgotPassword(false); setErrorMsg(''); setSuccessMsg(''); }}
                  className="text-brand-primary font-bold hover:underline cursor-pointer"
                >
                  Return to Sign In
                </button>
              </div>
            </form>
          ) : (
            /* Sign In / Sign Up Form */
            <form onSubmit={handleSubmit} className="space-y-4">
              {/* Full Name Field (Sign Up Only) */}
              {isSignup && (
                <div className="space-y-1.5">
                  <label className="text-xs font-medium text-zinc-300">Full Name</label>
                  <div className="relative">
                    <User className="absolute left-4 top-3.5 w-4 h-4 text-zinc-500" />
                    <input
                      type="text"
                      id="signup-fullname"
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      className="w-full bg-brand-dark-surface border border-brand-dark-border focus:border-brand-primary focus:ring-2 focus:ring-brand-primary/20 outline-none py-3 pl-11 pr-4 rounded-xl text-sm font-medium transition-all"
                      placeholder="Jane Doe"
                      required={isSignup}
                    />
                  </div>
                </div>
              )}

              {/* Username Field (Sign Up Only) */}
              {isSignup && (
                <div className="space-y-1.5">
                  <label className="text-xs font-medium text-zinc-300">Username</label>
                  <div className="relative">
                    <User className="absolute left-4 top-3.5 w-4 h-4 text-zinc-500" />
                    <input
                      type="text"
                      id="signup-username"
                      value={username}
                      onChange={(e) => setUsername(e.target.value)}
                      className="w-full bg-brand-dark-surface border border-brand-dark-border focus:border-brand-primary focus:ring-2 focus:ring-brand-primary/20 outline-none py-3 pl-11 pr-4 rounded-xl text-sm font-medium transition-all"
                      placeholder="datascientist"
                      required={isSignup}
                    />
                  </div>
                </div>
              )}

              {/* Identity (Username or Email) - Login Only */}
              {!isSignup && (
                <div className="space-y-1.5">
                  <label className="text-xs font-medium text-zinc-300">Username or Email</label>
                  <div className="relative">
                    <Mail className="absolute left-4 top-3.5 w-4 h-4 text-zinc-500" />
                    <input
                      type="text"
                      id="login-identity"
                      value={identity}
                      onChange={(e) => setIdentity(e.target.value)}
                      className="w-full bg-brand-dark-surface border border-brand-dark-border focus:border-brand-primary focus:ring-2 focus:ring-brand-primary/20 outline-none py-3 pl-11 pr-4 rounded-xl text-sm font-medium transition-all"
                      placeholder="username or email"
                      required={!isSignup}
                    />
                  </div>
                </div>
              )}

              {/* Email Address - Sign Up Only */}
              {isSignup && (
                <div className="space-y-1.5">
                  <label className="text-xs font-medium text-zinc-300">Email Address</label>
                  <div className="relative">
                    <Mail className="absolute left-4 top-3.5 w-4 h-4 text-zinc-500" />
                    <input
                      type="email"
                      id="signup-email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      className="w-full bg-brand-dark-surface border border-brand-dark-border focus:border-brand-primary focus:ring-2 focus:ring-brand-primary/20 outline-none py-3 pl-11 pr-4 rounded-xl text-sm font-medium transition-all"
                      placeholder="user@company.com"
                      required={isSignup}
                    />
                  </div>
                </div>
              )}

              {/* Password Field */}
              <div className="space-y-1.5">
                <div className="flex items-center justify-between">
                  <label className="text-xs font-medium text-zinc-300">Password</label>
                  {!isSignup && (
                    <button
                      type="button"
                      onClick={() => { setIsForgotPassword(true); setErrorMsg(''); setSuccessMsg(''); }}
                      className="text-xs text-brand-primary hover:underline cursor-pointer"
                    >
                      Forgot password?
                    </button>
                  )}
                </div>
                <div className="relative">
                  <KeyRound className="absolute left-4 top-3.5 w-4 h-4 text-zinc-500" />
                  <input
                    type="password"
                    id="login-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="w-full bg-brand-dark-surface border border-brand-dark-border focus:border-brand-primary focus:ring-2 focus:ring-brand-primary/20 outline-none py-3 pl-11 pr-4 rounded-xl text-sm font-medium transition-all"
                    placeholder="••••••••••••"
                    required
                  />
                </div>
              </div>

              {/* Submit CTA Button */}
              <button
                type="submit"
                id="login-submit"
                disabled={loading}
                className="w-full btn-genesis-primary py-3 rounded-full text-sm font-bold flex items-center justify-center gap-2 mt-2 disabled:opacity-60 cursor-pointer"
              >
                {loading ? 'Authenticating...' : isSignup ? 'Launch Workspace →' : 'Launch Workspace →'}
                <ArrowRight className="w-4 h-4" />
              </button>
            </form>
          )}

          {/* Demo account helper pill */}
          <div className="pt-2 text-center">
            <span className="text-[11px] text-zinc-400 font-mono">
              Local Demo: <strong className="text-violet-300">dummy_user</strong> / <strong className="text-violet-300">password123</strong>
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}
