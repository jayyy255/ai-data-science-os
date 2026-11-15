import React, { useState, useEffect, useRef } from 'react';
import { useNavigate, useLocation, Link } from 'react-router-dom';
import { useProjectStore } from '../store/useProjectStore';
import ThemeToggle from './ThemeToggle';
import { FolderKanban, Database, BarChart3, Sliders, Cpu, Eye, GitCommit, FileText, MessageSquare, Archive, Activity, Menu, X, LogOut, Sparkles, User, ChevronDown } from 'lucide-react';

export default function Layout({ children }) {
  const navigate = useNavigate();
  const location = useLocation();
  const { getActiveProject, activeProjectId, currentUser, logout, fetchProjects, error, clearError, loading, fetchProjectDetails, fetchProjectJobs } = useProjectStore();

  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const [showLogoutConfirm, setShowLogoutConfirm] = useState(false);
  const sidebarRef = useRef(null);
  const menuButtonRef = useRef(null);
  const mainRef = useRef(null);
  const userMenuRef = useRef(null);

  useEffect(() => {
    const handleOutsideClick = (event) => {
      if (userMenuRef.current && !userMenuRef.current.contains(event.target)) {
        setUserMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', handleOutsideClick);
    return () => document.removeEventListener('mousedown', handleOutsideClick);
  }, []);

  useEffect(() => {
    mainRef.current?.scrollTo(0, 0);
  }, [location.pathname]);

  useEffect(() => {
    if (!mobileMenuOpen) return;
    const sidebar = sidebarRef.current;
    const menuButton = menuButtonRef.current;
    const controls = () => [...sidebar.querySelectorAll('a[href], button:not([disabled])')];
    controls()[0]?.focus();
    const onKeyDown = event => {
      if (event.key === 'Escape') setMobileMenuOpen(false);
      if (event.key !== 'Tab') return;
      const items = controls();
      const first = items[0];
      const last = items[items.length - 1];
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus(); }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus(); }
    };
    const desktop = window.matchMedia('(min-width: 1024px)');
    const closeOnDesktop = () => { if (desktop.matches) setMobileMenuOpen(false); };
    document.addEventListener('keydown', onKeyDown);
    desktop.addEventListener('change', closeOnDesktop);
    return () => {
      document.removeEventListener('keydown', onKeyDown);
      desktop.removeEventListener('change', closeOnDesktop);
      if (!desktop.matches) menuButton?.focus();
    };
  }, [mobileMenuOpen]);

  const activeProject = getActiveProject();
  const activePath = location.pathname;

  useEffect(() => {
    fetchProjects().catch(() => {});
  }, [fetchProjects]);

  const isWorkspacePath = activePath !== '/' && activePath !== '/create-project' && activePath !== '/login' && activePath !== '/settings';
  const showSidebar = activeProjectId && isWorkspacePath;

  useEffect(() => {
    if (!activeProject.id || activeProject.status !== 'Training') return;
    const interval = setInterval(() => {
      fetchProjectDetails(activeProject.id).catch(() => {});
      fetchProjectJobs(activeProject.id);
    }, 3000);
    return () => clearInterval(interval);
  }, [activeProject.id, activeProject.status, fetchProjectDetails, fetchProjectJobs]);

  const navLinks = [
    { name: 'Project Overview', path: '/overview', icon: FolderKanban },
    { name: 'Timeline Auditing', path: '/timeline', icon: GitCommit },
    { name: 'Dataset Intelligence', path: '/dataset', icon: Database },
    { name: 'Chat Assistant', path: '/assistant', icon: MessageSquare },
    { name: 'EDA & Profiling', path: '/eda', icon: BarChart3 },
    { name: 'Feature Engineering', path: '/features', icon: Sliders },
    { name: 'Training & HPO', path: '/training', icon: Cpu },
    { name: 'Explainability (SHAP)', path: '/explainability', icon: Eye },
    { name: 'Knowledge Card', path: '/knowledge-card', icon: FileText },
    { name: 'Model Registry', path: '/registry', icon: Archive },
    { name: 'Monitoring & Drift', path: '/monitoring', icon: Activity },
  ];

  return (
    <div className="app-shell min-h-screen text-zinc-100 flex flex-col font-body">
      <a href="#main-content" className="skip-link" onClick={event => { event.preventDefault(); document.getElementById('main-content')?.focus(); }}>Skip to content</a>
      
      {/* Top Navbar */}
      <header className="glass-header h-16 px-4 lg:px-6 flex items-center justify-between sticky top-0 z-40">
        <div className="flex items-center gap-3">
          {showSidebar && (
            <button
              ref={menuButtonRef}
              aria-label={mobileMenuOpen ? 'Close navigation' : 'Open navigation'}
              aria-expanded={mobileMenuOpen}
              aria-controls="workspace-navigation"
              onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
              className="glass-icon-button p-2 hover:bg-brand-dark-card rounded-full border border-white/10 lg:hidden text-zinc-400"
            >
              <Menu className="w-5 h-5" />
            </button>
          )}

          {/* ADS Stitch Logo */}
          <Link to="/" className="flex items-center gap-2.5 cursor-pointer group">
            <div className="glass-logo w-9 h-9 rounded-xl flex items-center justify-center font-display font-black text-sm tracking-tight text-white group-hover:scale-105 transition-transform shadow-[0_0_15px_rgba(139,92,246,0.4)]">
              ADS
            </div>
            <div className="flex flex-col">
              <div className="flex items-center gap-1.5 leading-none">
                <span className="font-display font-extrabold text-lg tracking-tight text-white group-hover:text-brand-primary transition-colors">
                  ADS
                </span>
                <span className="text-[10px] uppercase font-mono tracking-widest text-violet-300 font-bold px-1.5 py-0.5 rounded-full bg-brand-primary/15 border border-brand-primary/30">
                  v4.19
                </span>
              </div>
              <span className="text-[10px] text-zinc-400 font-medium tracking-wide">Automated Platform</span>
            </div>
          </Link>

          {activeProject?.name && isWorkspacePath && (
            <div className="hidden xl:flex items-center gap-2 px-3 py-1 rounded-full bg-white/[0.03] border border-white/10 text-xs text-zinc-400">
              <span className="text-zinc-500 font-mono text-[10px] uppercase">Active:</span>
              <span className="font-semibold text-zinc-200 max-w-44 truncate">{activeProject.name}</span>
            </div>
          )}
        </div>

        {/* User Details & Action Controls */}
        <div className="flex items-center gap-2.5 sm:gap-3">
          <Link
            to="/create-project"
            className="hidden sm:inline-flex items-center gap-1.5 btn-genesis-primary px-4 py-2 text-xs font-bold"
          >
            <Sparkles className="w-3.5 h-3.5 text-white" />
            <span>New Project</span>
          </Link>

          <ThemeToggle />

          {currentUser && (
            <div className="relative" ref={userMenuRef}>
              <button
                type="button"
                id="user-menu-button"
                onClick={() => setUserMenuOpen(!userMenuOpen)}
                className="user-pill flex items-center gap-2 px-3.5 py-1.5 rounded-full text-xs font-mono text-zinc-300 hover:border-primary/50 transition-all cursor-pointer select-none"
                aria-expanded={userMenuOpen}
                aria-haspopup="true"
              >
                <div className="w-5 h-5 rounded-full bg-primary/20 text-primary flex items-center justify-center font-bold text-[10px]">
                  {(currentUser.username || 'U')[0].toUpperCase()}
                </div>
                <span className="username-label max-w-48 truncate">
                  <span className="hidden sm:inline text-zinc-400">user: </span>
                  <strong className="font-dataset-name text-primary font-semibold">
                    {currentUser.username || currentUser.email.split('@')[0]}
                  </strong>
                </span>
                <ChevronDown className={`w-3.5 h-3.5 text-zinc-400 transition-transform duration-150 ${userMenuOpen ? 'rotate-180' : ''}`} />
              </button>

              {/* User Dropdown Menu */}
              {userMenuOpen && (
                <div className="absolute right-0 mt-2 w-56 rounded-2xl bg-brand-dark-surface border border-brand-dark-border shadow-2xl p-2 z-50 animate-in fade-in slide-in-from-top-2 duration-150 backdrop-blur-xl">
                  {/* Header info */}
                  <div className="px-3 py-2 border-b border-brand-dark-border/40 mb-1">
                    <p className="text-xs font-bold text-white truncate">{currentUser.fullName || currentUser.username}</p>
                    <p className="text-[11px] font-mono text-zinc-400 truncate">{currentUser.email}</p>
                  </div>

                  {/* 1) Profile Details */}
                  <Link
                    to="/profile"
                    id="menu-profile-details"
                    onClick={() => setUserMenuOpen(false)}
                    className="flex items-center gap-2.5 px-3 py-2 text-xs font-medium text-zinc-200 hover:text-white hover:bg-primary/10 rounded-xl transition-colors cursor-pointer"
                  >
                    <User className="w-4 h-4 text-primary" />
                    <span>Profile Details</span>
                  </Link>

                  {/* 2) Logout */}
                  <button
                    type="button"
                    id="menu-logout-button"
                    onClick={() => {
                      setUserMenuOpen(false);
                      setShowLogoutConfirm(true);
                    }}
                    className="w-full flex items-center gap-2.5 px-3 py-2 text-xs font-medium text-red-400 hover:text-red-300 hover:bg-red-500/10 rounded-xl transition-colors cursor-pointer"
                  >
                    <LogOut className="w-4 h-4 text-red-400" />
                    <span>Logout</span>
                  </button>
                </div>
              )}
            </div>
          )}
        </div>
      </header>

      {/* Logout Confirmation Modal Popup */}
      {showLogoutConfirm && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm animate-in fade-in duration-150">
          <div className="bg-brand-dark-surface border border-brand-dark-border p-6 sm:p-7 rounded-3xl max-w-sm w-full shadow-2xl space-y-4">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-xl bg-red-500/15 text-red-400 flex items-center justify-center">
                <LogOut className="w-5 h-5" />
              </div>
              <div>
                <h3 className="font-display font-bold text-base text-white">Confirm Logout</h3>
                <p className="text-xs text-zinc-400">Are you sure you want to log out?</p>
              </div>
            </div>

            <p className="text-xs text-zinc-300 leading-relaxed bg-brand-dark-card/60 p-3 rounded-xl border border-brand-dark-border/40">
              Your active workspace session will be closed. Ongoing training jobs will continue on the cluster.
            </p>

            <div className="flex items-center justify-end gap-2.5 pt-2">
              <button
                type="button"
                id="cancel-logout-button"
                onClick={() => setShowLogoutConfirm(false)}
                className="btn-genesis-secondary px-4 py-2 text-xs font-bold cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                id="confirm-logout-button"
                onClick={async () => {
                  setShowLogoutConfirm(false);
                  try { await logout(); } finally { navigate('/login'); }
                }}
                className="px-4 py-2 rounded-full bg-red-600 hover:bg-red-500 text-white font-bold text-xs transition-colors cursor-pointer shadow-lg shadow-red-600/20"
              >
                Log Out
              </button>
            </div>
          </div>
        </div>
      )}

      <div className="flex flex-1 relative">
        {showSidebar && mobileMenuOpen && <button className="nav-scrim lg:hidden" aria-label="Close navigation backdrop" onClick={() => setMobileMenuOpen(false)} tabIndex={-1} />}
        
        {/* Sidebar Navigation */}
        {showSidebar && (
          <aside id="workspace-navigation" ref={sidebarRef} role={mobileMenuOpen ? 'dialog' : undefined} aria-modal={mobileMenuOpen || undefined} aria-label="Workspace navigation" className={`glass-sidebar ${mobileMenuOpen ? 'is-open' : ''}
            fixed inset-y-16 left-0 z-50 w-64 border border-brand-dark-border transform transition-transform duration-300 ease-in-out
            lg:translate-x-0 lg:static
            ${mobileMenuOpen ? 'translate-x-0' : '-translate-x-full'}
          `}>
            <div className="flex flex-col h-full justify-between p-4 overflow-y-auto">
              <nav className="space-y-1" aria-label="Project">
                <button aria-label="Close navigation" onClick={() => setMobileMenuOpen(false)} className="glass-icon-button mb-3 ml-auto flex items-center justify-center lg:hidden text-zinc-400"><X className="w-5 h-5" /></button>
                <div className="px-3 mb-2.5 text-[11px] font-mono tracking-widest text-brand-primary uppercase font-semibold">
                  Command Center
                </div>
                {navLinks.map((link) => {
                  const Icon = link.icon;
                  const isActive = activePath === link.path;
                  return (
                    <Link
                      key={link.path}
                      to={link.path}
                      aria-current={isActive ? 'page' : undefined}
                      onClick={() => setMobileMenuOpen(false)}
                      className={`
                        glass-nav-link flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm transition-all group
                        ${isActive
                          ? 'bg-gradient-to-r from-brand-primary/20 to-brand-primary/5 text-white border-l-2 border-brand-primary font-semibold'
                          : 'text-zinc-400 hover:bg-brand-primary/10 hover:text-white'}
                      `}
                    >
                      <Icon className={`w-4 h-4 group-hover:scale-110 transition-transform ${isActive ? 'text-brand-primary' : 'text-zinc-500'}`} />
                      <span>{link.name}</span>
                    </Link>
                  );
                })}
              </nav>

              <div className="mt-8 border-t border-brand-dark-border pt-4">
                <div className="bg-brand-dark-surface p-3.5 rounded-2xl border border-brand-dark-border text-xs shadow-lg shadow-black/30">
                  <div className="flex items-center gap-2 mb-1.5 text-brand-primary font-bold font-display">
                    <Sparkles className="w-3.5 h-3.5 text-brand-primary" />
                    <span>Gemini AI Engine</span>
                  </div>
                  <p className="text-zinc-400 leading-relaxed text-[11px]">
                    Continuous audit telemetry and drift detection active.
                  </p>
                </div>
              </div>
            </div>
          </aside>
        )}

        {/* Main Content Area */}
        <main id="main-content" ref={mainRef} tabIndex={-1} inert={mobileMenuOpen || undefined} className="glass-workspace flex-1 p-4 lg:p-7 overflow-y-auto w-full">
          {error && <div role="alert" className="mb-4 p-3.5 rounded-2xl border border-red-500/30 bg-red-950/20 text-red-300 text-sm flex items-center justify-between">{error} <button onClick={clearError} className="underline text-red-200 ml-3 cursor-pointer">Dismiss</button></div>}
          {loading && <p className="text-zinc-400 mb-3 text-sm">Loading projects...</p>}
          {!loading && !activeProject.id && isWorkspacePath && activePath !== '/create-project' ? <Link to="/create-project" className="text-brand-primary underline font-medium">Create a project to get started.</Link> : children}
        </main>
      </div>
    </div>
  );
}
