export function CompanyMark({ company }: { company: string | null }) {
  const name = (company ?? "").replace(/^Synthetic\s+/i, "").trim();
  const parts = name.split(/[\s-]+/u).filter(Boolean);
  const letters =
    parts.length > 1
      ? parts
          .slice(0, 2)
          .map((part) => Array.from(part)[0])
          .join("")
      : Array.from(name).slice(0, 2).join("");
  const tone =
    Array.from(name).reduce(
      (sum, char) => sum + (char.codePointAt(0) ?? 0),
      0,
    ) % 5;
  return (
    <span className="company-mark" data-tone={tone} aria-hidden="true">
      {letters.toUpperCase() || "–"}
    </span>
  );
}
