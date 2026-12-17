import type { ReactNode } from "react";

export function ProductHeading({
  title,
  description,
  icon,
  banner = false,
}: {
  title: string;
  description?: string;
  icon?: ReactNode;
  banner?: boolean;
}) {
  return (
    <header className="product-heading" data-banner={banner}>
      {icon && (
        <span className="product-heading-icon" aria-hidden="true">
          {icon}
        </span>
      )}
      <div>
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
    </header>
  );
}
