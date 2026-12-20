"use client";

import Link from "next/link";
import {
  Activity,
  Bookmark,
  Building2,
  ChevronDown,
  CircleUserRound,
  Columns3,
  House,
  History,
  Layers,
  Menu,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  Radar,
  Settings2,
  ShieldCheck,
  Sparkles,
  Sun,
  TriangleAlert,
  UserRound,
  X,
} from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { jobsLink, type Locale } from "../../lib/search";
import { strings } from "../../lib/i18n";

const icons = {
  dashboard: House,
  jobs: Search,
  recommended: Sparkles,
  pipeline: Columns3,
  saved: Bookmark,
  "career-profile": UserRound,
  preferences: Settings2,
  admin: ShieldCheck,
  "admin-overview": House,
  "admin-sources": Layers,
  "admin-companies": Building2,
  "admin-runs": History,
  "admin-quality": ShieldCheck,
  "admin-anomalies": TriangleAlert,
  "admin-health": Activity,
};

export type Destination = {
  id: keyof typeof icons;
  label: string;
  href: string;
  active: boolean;
};

export function ProductFrame({
  locale,
  main,
  workspace,
  administration,
  label,
  language,
  environment,
  account,
  admin,
  pipeline,
  children,
}: {
  locale: Locale;
  main: Destination[];
  workspace: Destination[];
  administration?: Destination;
  label: string;
  language: string;
  environment: string;
  account: {
    enabled: boolean;
    signedIn: boolean;
    name?: string;
    active: boolean;
  };
  admin: boolean;
  pipeline: boolean;
  children: ReactNode;
}) {
  const t = strings(locale);
  const he = locale === "he";
  const copy = he
    ? {
        open: "פתיחת תפריט",
        close: "סגירת תפריט",
        expand: "הרחבת סרגל הניווט",
        collapse: "כיווץ סרגל הניווט",
        theme: "ערכת צבעים כהה",
        account: "תפריט חשבון",
        searchJobs: "חיפוש משרות, חברות או כישורים",
        searchPipeline: "חיפוש וסינון במעקב",
        dock: "ניווט מהיר",
        shortJobs: "חיפוש",
        shortRecommendations: "מומלץ",
        shortPipeline: "מעקב",
        shortProfile: "פרופיל",
      }
    : {
        open: "Open navigation",
        close: "Close navigation",
        expand: "Expand sidebar",
        collapse: "Collapse sidebar",
        theme: "Dark theme",
        account: "Account menu",
        searchJobs: "Search jobs, companies, or skills",
        searchPipeline: "Search and filter pipeline",
        dock: "Quick navigation",
        shortJobs: "Discover",
        shortRecommendations: "Recommended",
        shortPipeline: "Pipeline",
        shortProfile: "Profile",
      };
  const drawer = useRef<HTMLDialogElement>(null);
  const menu = useRef<HTMLDetailsElement>(null);
  const search = useRef<HTMLInputElement>(null);
  const [collapsed, setCollapsed] = useState(false);
  const [theme, setTheme] = useState<"light" | "dark">();
  const [sectionAnchor, setSectionAnchor] = useState("#overview");

  useEffect(() => {
    setCollapsed(
      window.localStorage.getItem("careerradar-sidebar") === "collapsed",
    );
    const saved = window.localStorage.getItem("careerradar-theme");
    if (saved === "dark" || saved === "light") setTheme(saved);
    const viewport = window.matchMedia("(min-width: 901px)");
    const closeDrawer = () => {
      if (viewport.matches) drawer.current?.close();
    };
    const focusSearch = (event: KeyboardEvent) => {
      if (
        viewport.matches &&
        (event.metaKey || event.ctrlKey) &&
        event.key.toLowerCase() === "k" &&
        !event.defaultPrevented &&
        !document.querySelector("dialog[open]") &&
        search.current
      ) {
        event.preventDefault();
        search.current.focus();
      }
    };
    viewport.addEventListener("change", closeDrawer);
    window.addEventListener("keydown", focusSearch);
    const readAnchor = () => setSectionAnchor(location.hash || "#overview");
    if (admin) {
      readAnchor();
      window.addEventListener("hashchange", readAnchor);
    }
    return () => {
      viewport.removeEventListener("change", closeDrawer);
      window.removeEventListener("keydown", focusSearch);
      window.removeEventListener("hashchange", readAnchor);
    };
  }, [admin]);

  function collapse() {
    setCollapsed(!collapsed);
    window.localStorage.setItem(
      "careerradar-sidebar",
      collapsed ? "expanded" : "collapsed",
    );
  }

  function toggleTheme() {
    const dark =
      theme === "dark" ||
      (!theme && window.matchMedia("(prefers-color-scheme: dark)").matches);
    const next = dark ? "light" : "dark";
    setTheme(next);
    window.localStorage.setItem("careerradar-theme", next);
  }

  function navItem(item: Destination, close?: () => void, short = item.label) {
    const Icon = icons[item.id];
    if (item.href.startsWith("#")) {
      return (
        <a
          key={item.id}
          href={item.href}
          aria-current={sectionAnchor === item.href ? "location" : undefined}
          aria-label={item.label}
          title={item.label}
          onClick={close}
        >
          <Icon size={21} aria-hidden="true" />
          <span>{short}</span>
        </a>
      );
    }
    return (
      <Link
        key={item.id}
        href={item.href}
        aria-current={item.active ? "page" : undefined}
        aria-label={item.label}
        title={item.label}
        onClick={close}
      >
        <Icon size={21} aria-hidden="true" />
        <span>{short}</span>
      </Link>
    );
  }

  function navigation(close?: () => void) {
    return (
      <nav className="main-nav product-nav" aria-label={t.nav}>
        {main.length > 0 && (
          <div className="product-nav-group">
            {main.map((item) => navItem(item, close))}
          </div>
        )}
        {workspace.length > 0 && (
          <div className="product-nav-group">
            {workspace.map((item) => navItem(item, close))}
          </div>
        )}
        {administration && (
          <div className="product-nav-group product-nav-admin">
            {navItem(administration, close)}
          </div>
        )}
      </nav>
    );
  }

  function brand(close?: () => void) {
    return (
      <Link
        className="product-brand"
        href={`/${locale}`}
        onClick={close}
        aria-label="CareerRadar"
      >
        <span className="product-brand-mark" aria-hidden="true">
          <Radar size={23} strokeWidth={2.1} />
        </span>
        <bdi>CareerRadar</bdi>
      </Link>
    );
  }

  return (
    <div
      className={`workspace product-shell${admin ? " admin-workspace" : ""}`}
      data-collapsed={collapsed}
      data-theme={theme}
    >
      <a className="skip" href="#content">
        {t.skip}
      </a>
      <aside className="product-sidebar">
        {brand()}
        {navigation()}
        <div className="product-sidebar-foot">
          <span className="product-environment" title={environment}>
            <i aria-hidden="true" />
            <span>{environment}</span>
          </span>
          <button
            type="button"
            className="product-icon"
            onClick={collapse}
            aria-expanded={!collapsed}
            aria-label={collapsed ? copy.expand : copy.collapse}
            title={collapsed ? copy.expand : copy.collapse}
          >
            {collapsed ? (
              <PanelLeftOpen size={19} aria-hidden="true" />
            ) : (
              <PanelLeftClose size={19} aria-hidden="true" />
            )}
          </button>
        </div>
      </aside>
      <div className="product-main">
        <header className="product-top">
          <div className="product-top-start">
            <div className="product-mobile-brand">{brand()}</div>
            {admin ? (
              <span className="product-crumb">{label}</span>
            ) : (
              <form
                className="product-search"
                action={jobsLink(locale)}
                method="get"
              >
                <button
                  type="submit"
                  className="product-icon"
                  aria-label={copy.searchJobs}
                >
                  <Search size={18} aria-hidden="true" />
                </button>
                <label className="sr-only" htmlFor="product-search">
                  {copy.searchJobs}
                </label>
                <input
                  ref={search}
                  id="product-search"
                  name="q"
                  type="search"
                  dir="auto"
                  placeholder={copy.searchJobs}
                  maxLength={120}
                />
                <kbd aria-hidden="true">⌘ K</kbd>
              </form>
            )}
          </div>
          <div className="product-tools">
            {!admin && (
              <Link
                href={jobsLink(locale) + "#query"}
                className="product-icon product-mobile-search"
                data-pipeline-search={pipeline}
                aria-label={pipeline ? copy.searchPipeline : copy.searchJobs}
                onClick={(event) => {
                  if (!pipeline) return;
                  const filters = document.getElementById("pipeline-filters");
                  if (filters instanceof HTMLDetailsElement) {
                    event.preventDefault();
                    filters.open = true;
                    filters
                      .querySelector<HTMLInputElement>('input[type="search"]')
                      ?.focus();
                  }
                }}
              >
                <Search size={21} aria-hidden="true" />
              </Link>
            )}
            <button
              type="button"
              className="product-icon product-theme"
              aria-label={copy.theme}
              aria-pressed={theme ? theme === "dark" : undefined}
              title={copy.theme}
              onClick={toggleTheme}
            >
              <Moon className="theme-moon" size={19} aria-hidden="true" />
              <Sun className="theme-sun" size={19} aria-hidden="true" />
            </button>
            <Link
              className="product-language"
              href={language}
              lang={he ? "en" : "he"}
              hrefLang={he ? "en" : "he"}
            >
              {t.language}
            </Link>
            {account.enabled &&
              (account.signedIn ? (
                <details
                  ref={menu}
                  className="product-account"
                  onKeyDown={(event) => {
                    if (event.key === "Escape" && menu.current?.open) {
                      menu.current.open = false;
                      menu.current.querySelector("summary")?.focus();
                    }
                  }}
                >
                  <summary
                    className="product-icon"
                    aria-label={
                      account.name
                        ? `${account.name}, ${copy.account}`
                        : copy.account
                    }
                    title={copy.account}
                  >
                    <CircleUserRound size={20} aria-hidden="true" />
                    {account.name && (
                      <bdi className="product-account-name">{account.name}</bdi>
                    )}
                    <ChevronDown size={13} aria-hidden="true" />
                  </summary>
                  <div>
                    {account.name && (
                      <strong>
                        <bdi>{account.name}</bdi>
                      </strong>
                    )}
                    <Link
                      href={`/${locale}/profile`}
                      onClick={() => {
                        if (menu.current) menu.current.open = false;
                      }}
                      aria-current={account.active ? "page" : undefined}
                    >
                      {t.profile}
                    </Link>
                  </div>
                </details>
              ) : (
                <Link className="product-signin" href={`/${locale}/sign-in`}>
                  {t.signIn}
                </Link>
              ))}
            <button
              type="button"
              className="product-icon product-drawer-trigger"
              aria-label={copy.open}
              aria-haspopup="dialog"
              onClick={() => drawer.current?.showModal()}
            >
              <Menu size={23} aria-hidden="true" />
            </button>
          </div>
        </header>
        <main className="canvas product-canvas" id="content" tabIndex={-1}>
          {children}
        </main>
      </div>
      <dialog
        ref={drawer}
        className="product-drawer"
        aria-label={t.nav}
        onClick={(event) => {
          if (event.target === drawer.current) drawer.current?.close();
        }}
      >
        <div className="product-drawer-inner">
          <header>
            {brand(() => drawer.current?.close())}
            <button
              type="button"
              className="product-icon"
              aria-label={copy.close}
              onClick={() => drawer.current?.close()}
            >
              <X size={22} aria-hidden="true" />
            </button>
          </header>
          {navigation(() => drawer.current?.close())}
          <span className="product-environment">
            <i aria-hidden="true" />
            <span>{environment}</span>
          </span>
        </div>
      </dialog>
      {!admin && (
        <nav className="product-dock" aria-label={copy.dock}>
          {main
            .filter((item) => item.id !== "dashboard" || !account.signedIn)
            .map((item) =>
              navItem(
                item,
                undefined,
                item.id === "jobs"
                  ? copy.shortJobs
                  : item.id === "recommended"
                    ? copy.shortRecommendations
                    : undefined,
              ),
            )}
          {workspace
            .filter((item) => item.id === "pipeline")
            .map((item) => navItem(item, undefined, copy.shortPipeline))}
          {account.signedIn && (
            <Link
              href={`/${locale}/profile`}
              aria-current={account.active ? "page" : undefined}
              aria-label={copy.shortProfile}
            >
              <CircleUserRound size={19} aria-hidden="true" />
              <span>{copy.shortProfile}</span>
            </Link>
          )}
        </nav>
      )}
    </div>
  );
}
