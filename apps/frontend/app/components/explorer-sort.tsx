"use client";

export function ExplorerSort({
  label,
  relevance,
  newest,
  selected,
}: {
  label: string;
  relevance: string;
  newest: string;
  selected: "relevance" | "newest";
}) {
  return (
    <label className="explorer-sort">
      {label}
      <select
        name="sort"
        form="job-search-filters"
        defaultValue={selected}
        key={selected}
        onChange={(event) => event.currentTarget.form?.requestSubmit()}
      >
        <option value="relevance">{relevance}</option>
        <option value="newest">{newest}</option>
      </select>
    </label>
  );
}
