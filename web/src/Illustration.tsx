/** A pair of annotated pages, drawn here so the start screen works offline. */
export function Illustration() {
  return (
    <svg className="art" aria-hidden="true" viewBox="0 0 320 158" fill="none">
      <defs>
        <pattern width="11" height="11" patternUnits="userSpaceOnUse" id="dot">
          <circle cx="2" cy="2" r=".85" fill="#a1b7ab" />
        </pattern>
        <g id="lines" stroke="#8ca59e" strokeWidth="2" strokeLinecap="round">
          <path d="M0 0h51M0 7h62M0 14h45M0 27h57M0 34h49M0 41h59M0 54h62M0 61h45M0 68h53" />
        </g>
      </defs>
      <rect
        x="9"
        y="12"
        width="302"
        height="138"
        rx="60"
        fill="url(#dot)"
        opacity=".62"
      />
      <ellipse cx="163" cy="137" rx="110" ry="7" fill="#dce5db" opacity=".6" />
      <g transform="translate(62 25) rotate(-11 50 60)">
        <rect
          y="4"
          width="95"
          height="117"
          rx="5"
          fill="#e8e2d4"
          stroke="#83928b"
        />
        <rect
          width="95"
          height="117"
          rx="5"
          fill="#fffcf3"
          stroke="#567a70"
          strokeWidth="1.5"
        />
        <path
          d="M16 17h28"
          stroke="#2e665d"
          strokeWidth="4"
          strokeLinecap="round"
        />
        <path d="M13 54h62v12H13z" fill="#f7d498" />
        <use href="#lines" x="16" y="31" />
        <path d="M10 58h66" stroke="#b26940" strokeWidth="1.5" />
      </g>
      <g transform="translate(139 13) rotate(8 50 60)">
        <rect
          x="2"
          y="6"
          width="98"
          height="122"
          rx="5"
          fill="#a5c5b9"
          stroke="#356a5e"
        />
        <path
          d="M0 5Q0 0 5 0H79L98 19V118Q98 123 93 123H5Q0 123 0 118Z"
          fill="#fffef9"
          stroke="#356a5e"
          strokeWidth="1.7"
        />
        <path
          d="M79 0v14q0 5 5 5h14"
          stroke="#356a5e"
          strokeWidth="1.5"
          fill="#c4e0d9"
        />
        <path
          d="M16 17h35"
          stroke="#2e665d"
          strokeWidth="4"
          strokeLinecap="round"
        />
        <path d="M12 55h68v14H12z" fill="#a3ddcb" />
        <use href="#lines" x="16" y="31" />
        <path
          d="M17 109q15-18 7-3t9-4q-2 10 13 2"
          stroke="#386e65"
          strokeWidth="1.5"
          strokeLinecap="round"
        />
      </g>
      <g stroke="#164f49" strokeWidth="2">
        <path d="M238 110l30 29q5 6 11 0t-1-11l-32-25Z" fill="#0f655b" />
        <circle cx="221" cy="85" r="33" fill="#b2d6ca" />
        <circle cx="221" cy="85" r="27" fill="#f3fbf7" />
        <path
          d="M208 85l9 9 17-19"
          strokeWidth="5"
          strokeLinecap="round"
          strokeLinejoin="round"
          stroke="#087363"
        />
      </g>
      <path
        d="M118 14l-4-9m-7 15-8-6m164 38 12-9m-20 1 6-12m11 29 12-2"
        stroke="#b58a4a"
        strokeWidth="2.4"
        strokeLinecap="round"
      />
    </svg>
  );
}
