import React, { useState, useEffect, useRef } from 'react';
import { useNavigate, useLocation, Link } from 'react-router-dom';
import { useProjectStore } from '../store/useProjectStore';
import ThemeToggle from './ThemeToggle';
import { Menu, X, LogOut, User, ChevronDown } from 'lucide-react';

export default function Layout({ children }) {
  const navigate = useNavigate();
  const location = useLocation();
  const {
    getActiveProject, activeProjectId, currentUser, logout,
    fetchProjects, error, clearError, loading,
    fetchProjectDetails, fetchProjectJobs
  } = useProjectStore();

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
    window.scrollTo(0, 0);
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
    { name: 'Overview', path: '/overview' },
    { name: 'Agent', path: '/assistant' },
    { name: 'Timeline', path: '/timeline' },
    { name: 'Dataset', path: '/dataset' },
    { name: 'EDA and profiling', path: '/eda' },
    { name: 'Feature engineering', path: '/features' },
    { name: 'Training', path: '/training' },
    { name: 'Explainability', path: '/explainability' },
    { name: 'Knowledge card', path: '/knowledge-card' },
    { name: 'Model registry', path: '/registry' },
    { name: 'Monitoring and drift', path: '/monitoring' },
  ];

  return (
    <div className="app-shell min-h-screen text-[var(--ink)] flex flex-col font-body bg-[var(--bg)]">
      <a href="#main-content" className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:p-3 focus:bg-[var(--accent)] focus:text-[var(--accent-ink)] focus:rounded-md">
        Skip to content
      </a>

      {/* ====================================================================
          TOP NAVBAR (design-taste standard: 72px fixed, architectural 1px hairline)
          ==================================================================== */}
      <header className="app-header h-[64px] px-6 lg:px-8 flex items-center justify-between sticky top-0 z-40">
        <div className="flex items-center gap-4">
          {showSidebar && (
            <button
              ref={menuButtonRef}
              aria-label={mobileMenuOpen ? 'Close navigation' : 'Open navigation'}
              aria-expanded={mobileMenuOpen}
              onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
              className="p-2 hover:bg-[var(--surface-subtle)] rounded-lg border border-[var(--border)] lg:hidden text-[var(--muted)]"
            >
              <Menu className="w-5 h-5" />
            </button>
          )}

          <Link to="/" className="font-display text-[22px] font-semibold tracking-tight text-[var(--ink)]" aria-label="ADS projects">ADS</Link>
          <nav className="hidden md:flex items-center gap-2 font-mono text-[12px] text-[var(--muted)]" aria-label="Breadcrumb">
            <span aria-hidden="true">/</span>
            <Link to="/" className={activePath === '/' ? 'text-[var(--ink)]' : 'hover:text-[var(--ink)]'}>Projects</Link>
            {activeProject?.name && isWorkspacePath && (<>
              <span aria-hidden="true">/</span>
              <span className="text-[var(--ink)] max-w-56 truncate">{activeProject.name}</span>
            </>)}
            {activePath === '/create-project' && (<><span aria-hidden="true">/</span><span className="text-[var(--ink)]">New project</span></>)}
          </nav>
        </div>

        {/* User Details & Action Controls */}
        <div className="flex items-center gap-3">
          {activePath !== '/' && activePath !== '/create-project' && (
          <Link
            to="/create-project"
            className="hidden sm:inline-flex np-pill np-pill--solid"
          >
            <span>+ New project</span>
          </Link>
          )}

          <ThemeToggle />

          {currentUser && (
            <div className="relative" ref={userMenuRef}>
              <button
                type="button"
                id="user-menu-button"
                onClick={() => setUserMenuOpen(!userMenuOpen)}
                className="user-pill flex items-center gap-2 px-3 py-1.5 rounded-full text-[13px] text-[var(--ink-secondary)] hover:border-[var(--border-hover)] transition-all cursor-pointer select-none"
                aria-expanded={userMenuOpen}
                aria-haspopup="true"
              >
                <div className="w-5 h-5 rounded-full bg-[var(--surface-subtle)] border border-[var(--border)] text-[var(--ink)] flex items-center justify-center font-bold text-[10px]">
                  {(currentUser.username || 'U')[0].toUpperCase()}
                </div>
                <span className="username-label max-w-48 truncate">
                  
                  <strong className="text-[var(--ink)] font-semibold">
                    {currentUser.username || currentUser.email.split('@')[0]}
                  </strong>
                </span>
                <ChevronDown className={`w-3.5 h-3.5 text-[var(--muted)] transition-transform duration-150 ${userMenuOpen ? 'rotate-180' : ''}`} />
              </button>

              {/* User Dropdown Menu */}
              {userMenuOpen && (
                <div className="absolute right-0 mt-2 w-56 rounded-2xl bg-[var(--surface)] border border-[var(--border)] shadow-2xl p-2 z-50 animate-in fade-in slide-in-from-top-2 duration-150 backdrop-blur-xl">
                  {/* Header info */}
                  <div className="px-3 py-2 border-b border-[var(--border)] mb-1">
                    <p className="text-xs font-bold text-[var(--ink)] truncate">{currentUser.fullName || currentUser.username}</p>
                    <p className="text-[11px] font-mono text-[var(--muted)] truncate">{currentUser.email}</p>
                  </div>

                  {/* 1) Profile Details */}
                  <Link
                    to="/profile"
                    id="menu-profile-details"
                    onClick={() => setUserMenuOpen(false)}
                    className="flex items-center gap-2.5 px-3 py-2 text-xs font-medium text-[var(--ink-secondary)] hover:text-[var(--ink)] hover:bg-[var(--surface-subtle)] rounded-xl transition-colors cursor-pointer"
                  >
                    <User className="w-4 h-4 text-[var(--accent)]" />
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
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-in fade-in duration-150">
          <div className="bg-[var(--surface)] border border-[var(--border)] p-6 sm:p-7 rounded-2xl max-w-sm w-full shadow-2xl space-y-4">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-xl bg-red-500/15 text-red-400 flex items-center justify-center">
                <LogOut className="w-5 h-5" />
              </div>
              <div>
                <h3 className="font-display font-bold text-base text-[var(--ink)]">Confirm Logout</h3>
                <p className="text-xs text-[var(--muted)]">Are you sure you want to log out?</p>
              </div>
            </div>

            <p className="text-xs text-[var(--ink-secondary)] leading-relaxed bg-[var(--surface-subtle)] p-3 rounded-xl border border-[var(--border)]">
              Your active workspace session will be closed. Ongoing training jobs will continue on the cluster.
            </p>

            <div className="flex items-center justify-end gap-2.5 pt-2">
              <button
                type="button"
                id="cancel-logout-button"
                onClick={() => setShowLogoutConfirm(false)}
                className="btn-taste-secondary px-4 py-2 text-xs font-semibold cursor-pointer h-9"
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
                className="px-4 py-2 rounded-full bg-red-600 hover:bg-red-500 text-white font-semibold text-xs transition-colors cursor-pointer shadow-lg shadow-red-600/20 h-9"
              >
                Log Out
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Main App Content Layout */}
      <div className="flex flex-1 relative">
        {showSidebar && mobileMenuOpen && (
          <button
            className="fixed inset-0 z-30 bg-black/60 backdrop-blur-sm lg:hidden"
            aria-label="Close navigation backdrop"
            onClick={() => setMobileMenuOpen(false)}
            tabIndex={-1}
          />
        )}

        {/* Sidebar Navigation */}
        {showSidebar && (
          <aside
            ref={sidebarRef}
            id="workspace-navigation"
            className={`w-64 border-r border-[var(--grid-line)] bg-[var(--bg)] flex flex-col justify-between fixed lg:sticky top-[64px] h-[calc(100vh-64px)] z-40 transition-transform duration-200 ${
              mobileMenuOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'
            }`}
          >
            <div className="overflow-y-auto">
              <div className="px-4 pt-6 pb-4">
                <p className="np-label">Project</p>
                <p className="mt-2 font-display text-[20px] font-semibold uppercase tracking-[-0.03em] leading-[1.05] text-[var(--ink)] line-clamp-2" title={activeProject.name}>{activeProject.name || '—'}</p>
              </div>
              {navLinks.map((link, index) => {
                const isActive = activePath === link.path;
                return (
                  <Link
                    key={link.path}
                    to={link.path}
                    aria-current={isActive ? 'page' : undefined}
                    onClick={() => setMobileMenuOpen(false)}
                    className="side-link"
                  >
                    <span className="side-link__n">{String(index + 1).padStart(2, '0')}</span>
                    <span>{link.name}</span>
                  </Link>
                );
              })}
            </div>

            <div className="py-4 border-t border-[var(--grid-line)] px-4 min-w-0">
              <p className="mt-0.5 flex items-center gap-1.5 text-[11px] font-mono text-[var(--muted)]">
                <span className={`w-1.5 h-1.5 rounded-full ${activeProject.status === 'Training' ? 'bg-[var(--warning)] animate-pulse' : 'bg-[var(--success)]'}`}></span>
                <span className="truncate">{activeProject.status || 'No status'}</span>
              </p>
            </div>
          </aside>
        )}

        {/* Main Workspace Scroll Area */}
        <main
          ref={mainRef}
          id="main-content"
          tabIndex={-1}
          className="flex-1 px-6 lg:px-10 py-8 lg:py-10 overflow-y-auto max-w-[1400px] mx-auto w-full"
        >
          {error && (
            <div className="mb-6 p-4 rounded-xl bg-red-500/10 border border-red-500/25 text-red-300 text-xs font-mono flex items-center justify-between">
              <span>{error}</span>
              <button onClick={clearError} className="text-red-400 hover:text-white">
                <X className="w-4 h-4" />
              </button>
            </div>
          )}
          {children}
        </main>
      </div>
    </div>
  );
}
