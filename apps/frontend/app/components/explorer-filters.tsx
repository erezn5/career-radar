"use client";

import { useEffect, useRef, type ReactNode } from "react";

export function ExplorerFilters({
  label,
  selected,
  children,
  openOnMobile = false,
  id,
}: {
  label: string;
  selected: number;
  children: ReactNode;
  openOnMobile?: boolean;
  id?: string;
}) {
  const disclosure = useRef<HTMLDetailsElement>(null);

  useEffect(() => {
    const layout = window.matchMedia("(min-width: 681px)");
    const sync = () => {
      if (disclosure.current)
        disclosure.current.open = layout.matches || openOnMobile;
    };
    sync();
    layout.addEventListener("change", sync);
    return () => layout.removeEventListener("change", sync);
  }, [openOnMobile]);

  return (
    <details id={id} className="explorer-filters" ref={disclosure} open>
      <summary>
        {label} {selected > 0 && <span className="tag">{selected}</span>}
      </summary>
      {children}
    </details>
  );
}
