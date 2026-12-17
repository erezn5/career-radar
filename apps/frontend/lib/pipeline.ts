import type { ApplicationStatus } from "./contracts";
import type { Locale } from "./search";

export const stages = [
  "saved",
  "applied",
  "interview",
  "offer",
  "closed",
] as const;
export type Stage = (typeof stages)[number];

export function applicationStage(status: ApplicationStatus): Stage {
  return status === "rejected" || status === "withdrawn" ? "closed" : status;
}

const en = {
  title: "My Career Pipeline",
  introduction: "Keep track of promising jobs and applications at every stage.",
  board: "Board",
  list: "List",
  view: "Pipeline view",
  stages: {
    saved: "Saved",
    applied: "Applied",
    interview: "Interview",
    offer: "Offer",
    closed: "Closed",
  },
  empty: {
    saved: "Save a job from the explorer to start here.",
    applied: "Jobs you’ve applied to will appear here.",
    interview: "Move applications here when an interview is confirmed.",
    offer: "Keep track of offers here.",
    closed: "Rejected and withdrawn applications will appear here.",
  },
  laneDescription: {
    saved: "Jobs to revisit",
    applied: "Submitted applications",
    interview: "Active interviews",
    offer: "Offers to review",
    closed: "Completed applications",
  },
  stageNavigation: "Jump to stage",
  dropHere: "Drop here to move",
  search: "Find a role, company, or location",
  allStages: "All stages",
  stageFilter: "Stage",
  noResults: "No jobs on this page match your filters.",
  drag: "Drag a card to move it. On touch, press and hold.",
  dismiss: "Dismiss notification",
  invalidDrop: "This card can’t move to that stage.",
  dragCancelled: "Move cancelled.",
  move: "Move",
  change: "Move to stage",
  destination: "New stage",
  savedDate: "Saved",
  score: "Compatibility",
  confirmation: "Record a submitted application",
  confirmCopy:
    "Confirm that you already submitted this application. CareerRadar only records it in your pipeline.",
  confirm: "Confirm and track",
  close: "Close application",
  closeReason: "Outcome",
  choose: "Choose an outcome",
  cancel: "Cancel",
  saving: "Saving…",
  moved: "Pipeline updated.",
  failed:
    "Changes could not be verified. Refresh the board before trying again.",
  changed:
    "This application was already recorded or changed in another tab. Refresh the board.",
  expired: "Your session expired. Sign in again to update your pipeline.",
  edit: "Edit date and notes",
  previousBatch: "Previous records",
  nextBatch: "More records",
  yourProgress: "Your progress",
  openPipeline: "Open pipeline",
  explorePrompt:
    "Save a promising job or record an application to start your pipeline.",
  guestPrompt: "Sign in to save opportunities and track applications.",
  guestAction: "Sign in to track jobs",
  recommendationPrompt:
    "See how your confirmed skills and experience line up with open roles.",
  completeProfile: "Complete your career profile to get recommendations.",
  recentWork: "Continue where you left off",
};

const he: typeof en = {
  title: "מעקב הקריירה שלי",
  introduction: "עקבו אחר משרות מעניינות ומועמדויות בכל שלב.",
  board: "לוח",
  list: "רשימה",
  view: "תצוגת מעקב",
  stages: {
    saved: "נשמרו",
    applied: "הוגשו",
    interview: "ראיון",
    offer: "הצעה",
    closed: "נסגרו",
  },
  empty: {
    saved: "שמרו משרה מחיפוש המשרות כדי להתחיל.",
    applied: "משרות שהגשתם אליהן מועמדות יופיעו כאן.",
    interview: "העבירו לכאן מועמדויות לאחר תיאום ראיון.",
    offer: "כאן תוכלו לעקוב אחר הצעות עבודה.",
    closed: "מועמדויות שנדחו או נמשכו יופיעו כאן.",
  },
  laneDescription: {
    saved: "משרות לעיון בהמשך",
    applied: "מועמדויות שהוגשו",
    interview: "ראיונות בתהליך",
    offer: "הצעות לבדיקה",
    closed: "מועמדויות שנסגרו",
  },
  stageNavigation: "מעבר לשלב",
  dropHere: "שחררו כאן להעברה",
  search: "חיפוש לפי תפקיד, חברה או מיקום",
  allStages: "כל השלבים",
  stageFilter: "שלב",
  noResults: "אין משרות בעמוד הנוכחי שמתאימות לסינון.",
  drag: "גררו כרטיס כדי להעביר אותו. במסך מגע לחצו לחיצה ממושכת.",
  dismiss: "סגירת ההתראה",
  invalidDrop: "לא ניתן להעביר את הכרטיס לשלב הזה.",
  dragCancelled: "ההעברה בוטלה.",
  move: "העברה",
  change: "העברה לשלב",
  destination: "שלב חדש",
  savedDate: "נשמרה",
  score: "התאמה",
  confirmation: "תיעוד מועמדות שהוגשה",
  confirmCopy:
    "אשרו שכבר הגשתם את המועמדות. CareerRadar רק מתעדת אותה במעקב שלכם.",
  confirm: "אישור ותיעוד",
  close: "סגירת מועמדות",
  closeReason: "תוצאה",
  choose: "בחירת תוצאה",
  cancel: "ביטול",
  saving: "שומר…",
  moved: "המעקב עודכן.",
  failed: "לא ניתן היה לאמת את השינוי. רעננו את הלוח לפני ניסיון נוסף.",
  changed: "המועמדות כבר תועדה או השתנתה בחלון אחר. רעננו את הלוח.",
  expired: "פג תוקף ההתחברות. התחברו שוב כדי לעדכן את המעקב.",
  edit: "עריכת תאריך והערות",
  previousBatch: "לרשומות הקודמות",
  nextBatch: "לרשומות נוספות",
  yourProgress: "ההתקדמות שלכם",
  openPipeline: "למעקב הקריירה",
  explorePrompt: "שמרו משרה מעניינת או תעדו מועמדות כדי להתחיל לעקוב.",
  guestPrompt: "התחברו כדי לשמור משרות ולעקוב אחר מועמדויות.",
  guestAction: "כניסה למעקב אחר משרות",
  recommendationPrompt:
    "בדקו איך הכישורים והניסיון שאישרתם מתאימים למשרות הפתוחות.",
  completeProfile: "השלימו את הפרופיל המקצועי כדי לקבל המלצות.",
  recentWork: "המשיכו מאיפה שעצרתם",
};

export function pipelineCopy(locale: Locale) {
  return locale === "he" ? he : en;
}
