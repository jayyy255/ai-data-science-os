import React, { useState, useEffect } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useProjectStore } from '../store/useProjectStore';
import ThemeToggle from '../components/ThemeToggle';
import { KeyRound, Mail, User, AlertCircle, CheckCircle, ArrowRight, Terminal } from 'lucide-react';

export default function LoginPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const currentUser = useProjectStore((state) => state.currentUser);
  const login = useProjectStore((state) => state.login);
  const signup = useProjectStore((state) => state.signup);
  const forgotPassword = useProjectStore((state) => state.forgotPassword);

  useEffect(() => {
    if (currentUser) {
      navigate('/');
    }
  }, [currentUser, navigate]);

  // "Start a project" on the landing page opens this page in sign-up mode.
  const [isSignup, setIsSignup] = useState(searchParams.get('mode') === 'signup');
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
    <div className="min-h-screen text-[var(--ink)] flex font-body bg-[var(--bg)] relative overflow-hidden">
      <div className="absolute top-5 right-5 z-30">
        <ThemeToggle />
      </div>

      {/* Left pane: what the product does, in the landing page's palette and type */}
      <div className="hidden lg:flex w-1/2 relative overflow-hidden text-white" style={{ background: 'var(--grad)' }}>
        <div className="absolute -right-24 -bottom-24 w-[520px] h-[520px] rounded-full border border-white/20" aria-hidden="true" />
        <div className="absolute -right-8 -bottom-8 w-[360px] h-[360px] rounded-full border border-white/25" aria-hidden="true" />
        <div className="relative flex flex-col justify-between w-full p-12 xl:p-16 [--ink:#fff] [--ink-secondary:rgba(255,255,255,.88)] [--muted:rgba(255,255,255,.75)] [--border:rgba(255,255,255,.3)] [--accent:#fff]">
          <a href="#/" className="inline-flex items-center gap-2.5 font-display text-xl text-[var(--ink)]">
            <span className="grid grid-cols-2 gap-[3px]" aria-hidden="true">
              <i className="w-[9px] h-[9px] rounded-full bg-[var(--accent)]"></i><i className="w-[9px] h-[9px] rounded-full bg-[var(--accent)]"></i>
              <i className="w-[9px] h-[9px] rounded-full bg-[var(--accent)]"></i><i className="w-[9px] h-[9px] rounded-[2px] bg-[var(--accent)]"></i>
            </span>
            ADS
          </a>
          <div className="max-w-md">
            <h2 className="display-lg">AutoML agent for <span className="font-serif italic normal-case font-normal">tabular data</span></h2>
            <p className="mt-6 text-lg leading-8 text-[var(--ink-secondary)]">
              Upload a CSV and name the column to predict. The agent prepares the features, tunes five models for the task in an isolated sandbox and registers the best one.
            </p>
          </div>
          <ol className="grid grid-cols-4 gap-4 border-t border-[var(--border)] pt-4 text-[13px] text-[var(--muted)]">
            {['Upload a CSV', 'Agent prepares data', 'Five models tuned', 'Download the model'].map((step, index) => (
              <li key={step}><span className="block font-mono text-[var(--ink)]">0{index + 1}</span>{step}</li>
            ))}
          </ol>
        </div>
      </div>

      {/* Right Pane - Minimalist Authentication Terminal */}
      <div className="w-full lg:w-1/2 flex items-center justify-center p-6 sm:p-12 bg-[var(--bg)] relative overflow-hidden">
        <div className="orb orb--a w-[420px] h-[420px] -left-24 top-10" aria-hidden="true" />
        <div className="orb orb--b w-[320px] h-[320px] right-0 bottom-0" style={{ animationDelay: '-6s' }} aria-hidden="true" />
        <div className="glass relative max-w-md w-full space-y-8 rounded-[28px] p-8 sm:p-10">
          <div>
            <a href="#/" className="lg:hidden inline-flex font-display text-2xl text-[var(--ink)] mb-8">ADS</a>
            {!isForgotPassword && (
              <div className="grid grid-cols-2 p-1 mb-8 rounded-full border border-[var(--border-hover)]" role="tablist" aria-label="Account">
                {[[false, 'Sign in'], [true, 'Create account']].map(([signup, label]) => (
                  <button key={label} type="button" role="tab" aria-selected={isSignup === signup} onClick={() => toggleMode(signup)}
                    className={`h-10 rounded-full font-mono text-[12.5px] transition-colors ${isSignup === signup ? 'text-white shadow-[0_6px_20px_rgba(44,108,188,.35)]' : 'text-[var(--ink-secondary)] hover:text-[var(--ink)]'}`}
                    style={isSignup === signup ? { background: 'var(--grad)' } : undefined}>
                    {label}
                  </button>
                ))}
              </div>
            )}
            <span className="eyebrow block mb-2">{isForgotPassword ? 'Account recovery' : isSignup ? 'New account' : 'Welcome back'}</span>
            <h1 className="display-md">
              {isForgotPassword ? 'Reset password' : isSignup ? 'Create account' : 'Sign in'}
            </h1>
            <p className="text-sm text-[var(--muted)] mt-3 font-normal">
              {isForgotPassword
                ? 'Enter your email and we will send reset instructions.'
                : isSignup
                ? 'Create an account to start your first project.'
                : 'Open your projects, ask the agent and download your models.'}
            </p>
          </div>

          {/* Feedback Alerts */}
          {errorMsg && (
            <div className="p-3.5 rounded-xl bg-red-500/10 border border-red-500/25 text-red-400 text-xs font-mono flex items-center gap-2.5">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{errorMsg}</span>
            </div>
          )}
          {successMsg && (
            <div className="p-3.5 rounded-xl bg-emerald-500/10 border border-emerald-500/25 text-emerald-400 text-xs font-mono flex items-center gap-2.5">
              <CheckCircle className="w-4 h-4 shrink-0" />
              <span>{successMsg}</span>
            </div>
          )}

          {/* Authentication Form */}
          {isForgotPassword ? (
            <form onSubmit={handleForgotPasswordSubmit} className="space-y-4">
              <div>
                <label className="block text-[13px] font-medium text-[var(--ink-secondary)] mb-1.5">
                  Email Address
                </label>
                <div className="relative">
                  <Mail className="absolute left-3.5 top-3 w-4 h-4 text-[var(--muted)]" />
                  <input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="you@company.com"
                    className="w-full pl-10 pr-4 py-2.5 rounded-lg bg-[var(--surface)] border border-[var(--border)] text-sm text-[var(--ink)]"
                    required
                  />
                </div>
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full btn-solid !h-11 text-sm"
              >
                {loading ? 'Processing...' : 'Send Reset Link'}
              </button>

              <div className="text-center pt-2">
                <button
                  type="button"
                  onClick={() => setIsForgotPassword(false)}
                  className="text-xs text-[var(--muted)] hover:text-[var(--ink)]"
                >
                  ← Back to sign in
                </button>
              </div>
            </form>
          ) : (
            <form onSubmit={handleSubmit} className="space-y-4">
              {isSignup && (
                <>
                  <div>
                    <label className="block text-[13px] font-medium text-[var(--ink-secondary)] mb-1.5">
                      Full name
                    </label>
                    <div className="relative">
                      <User className="absolute left-3.5 top-3 w-4 h-4 text-[var(--muted)]" />
                      <input
                        type="text"
                        value={fullName}
                        onChange={(e) => setFullName(e.target.value)}
                        placeholder="Alex Morgan"
                        className="w-full pl-10 pr-4 py-2.5 rounded-lg bg-[var(--surface)] border border-[var(--border)] text-sm text-[var(--ink)]"
                        required
                      />
                    </div>
                  </div>

                  <div>
                    <label className="block text-[13px] font-medium text-[var(--ink-secondary)] mb-1.5">
                      Username
                    </label>
                    <div className="relative">
                      <Terminal className="absolute left-3.5 top-3 w-4 h-4 text-[var(--muted)]" />
                      <input
                        type="text"
                        value={username}
                        onChange={(e) => setUsername(e.target.value)}
                        placeholder="alex_morgan"
                        className="w-full pl-10 pr-4 py-2.5 rounded-lg bg-[var(--surface)] border border-[var(--border)] text-sm text-[var(--ink)] font-mono"
                        required
                      />
                    </div>
                  </div>

                  <div>
                    <label className="block text-[13px] font-medium text-[var(--ink-secondary)] mb-1.5">
                      Email Address
                    </label>
                    <div className="relative">
                      <Mail className="absolute left-3.5 top-3 w-4 h-4 text-[var(--muted)]" />
                      <input
                        type="email"
                        value={email}
                        onChange={(e) => setEmail(e.target.value)}
                        placeholder="alex@company.com"
                        className="w-full pl-10 pr-4 py-2.5 rounded-lg bg-[var(--surface)] border border-[var(--border)] text-sm text-[var(--ink)]"
                        required
                      />
                    </div>
                  </div>
                </>
              )}

              {!isSignup && (
                <div>
                  <label className="block text-[13px] font-medium text-[var(--ink-secondary)] mb-1.5">
                    Username or Email
                  </label>
                  <div className="relative">
                    <User className="absolute left-3.5 top-3 w-4 h-4 text-[var(--muted)]" />
                    <input
                      type="text"
                      id="login-identity"
                      value={identity}
                      onChange={(e) => setIdentity(e.target.value)}
                      placeholder="dummy_user"
                      className="w-full pl-10 pr-4 py-2.5 rounded-lg bg-[var(--surface)] border border-[var(--border)] text-sm text-[var(--ink)]"
                      required
                    />
                  </div>
                </div>
              )}

              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <label className="block text-[13px] font-medium text-[var(--ink-secondary)]">
                    Password
                  </label>
                  {!isSignup && (
                    <button
                      type="button"
                      onClick={() => setIsForgotPassword(true)}
                      className="text-[11px] text-[var(--muted)] hover:text-[var(--ink)]"
                    >
                      Forgot password?
                    </button>
                  )}
                </div>
                <div className="relative">
                  <KeyRound className="absolute left-3.5 top-3 w-4 h-4 text-[var(--muted)]" />
                  <input
                    type="password"
                    id="login-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="••••••••••••"
                    className="w-full pl-10 pr-4 py-2.5 rounded-lg bg-[var(--surface)] border border-[var(--border)] text-sm text-[var(--ink)] font-mono"
                    required
                  />
                </div>
              </div>

              <button
                type="submit"
                id="login-submit"
                disabled={loading}
                className="w-full btn-solid !h-11 text-sm"
              >
                <span>{loading ? 'Please wait…' : isSignup ? 'Create account' : 'Sign in'}</span>
                <ArrowRight className="w-4 h-4" />
              </button>
            </form>
          )}

          {isForgotPassword && (
            <div className="pt-4 border-t border-[var(--border)] text-xs">
              <button type="button" onClick={() => toggleMode(false)} className="text-[var(--ink)] font-semibold hover:underline cursor-pointer">← Back to sign in</button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
