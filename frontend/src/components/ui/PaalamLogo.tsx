interface PaalamLogoProps {
  size?: number;
  className?: string;
}

/**
 * Minimalistic geometric mark for Paalam ("bridge" in Malayalam):
 * an architectural arch resting over a clean horizontal deck, topped
 * with a brass crest point symbolizing the Malayalam-English crossing.
 */
export function PaalamLogo({ size = 32, className = "" }: PaalamLogoProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 32 32"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
      className={`shrink-0 ${className}`}
    >
      <rect width="32" height="32" rx="8.5" fill="#141917" />
      <rect
        x="0.5"
        y="0.5"
        width="31"
        height="31"
        rx="8"
        stroke="#FCFBF8"
        strokeOpacity="0.1"
      />
      {/* Bridge deck */}
      <path
        d="M6.5 21.75H25.5"
        stroke="#FCFBF8"
        strokeWidth="1.75"
        strokeLinecap="round"
      />
      {/* Twin subtle arches forming a graceful bridge span */}
      <path
        d="M7.5 21.75C9.2 15.8 12.6 13.6 16 13.6C19.4 13.6 22.8 15.8 24.5 21.75"
        stroke="#FCFBF8"
        strokeWidth="1.9"
        strokeLinecap="round"
      />
      {/* Secondary hairline inner span */}
      <path
        d="M11 21.75C12.2 18.2 14 16.9 16 16.9C18 16.9 19.8 18.2 21 21.75"
        stroke="#7FD1BC"
        strokeOpacity="0.7"
        strokeWidth="1.25"
        strokeLinecap="round"
      />
      {/* Brass crest beacon */}
      <circle cx="16" cy="9.4" r="1.7" fill="#D28D52" />
    </svg>
  );
}
