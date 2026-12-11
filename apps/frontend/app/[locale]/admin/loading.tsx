export default function Loading() {
  return (
    <main className="canvas admin-loading" id="content" tabIndex={-1}>
      <div className="state card" role="status" aria-live="polite">
        <span className="spinner" aria-hidden="true" />
        <span className="admin-loading-en" lang="en">
          Loading operations data…
        </span>
        <span className="admin-loading-he" lang="he" dir="rtl">
          טוען נתוני תפעול…
        </span>
      </div>
    </main>
  );
}
