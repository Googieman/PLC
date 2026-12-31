import { memo } from "react";
const ticks = (n: number) => Array.from({ length: n }, (_, i) => i);
const cell = (x: number, y: number) => `translate(${x} ${y})`;

function Wheel({ x, y }: { x: number; y: number }) {
  return (
    <g transform={cell(x, y)}>
      <rect x="-12" width="24" height="52" fill="url(#steel)" />
      <rect x="-12" width="24" height="18" fill="#111c30" opacity=".6" />
      <path d="M-14 46 H14 V54 H-14Z" fill="#35485d" stroke="#1c293d" />
      <path d="M-9 47H9" stroke="#8ca1b6" />
      <path d="M-14 54H14" stroke="#0c1320" strokeWidth="4" />
    </g>
  );
}
function Box({ x, y }: { x: number; y: number }) {
  return (
    <g transform={cell(x, y)}>
      <path
        d="M-51 25h71l42 -26 -71 -3z"
        fill="#060c16"
        opacity=".55"
        filter="url(#blur)"
      />
      <path d="M-41 -26L-12 -45H43L15 -26Z" fill="#ffdc9a" />
      <path d="M-41 -26H15V18H-41Z" fill="url(#carton)" />
      <path d="M15 -26L43 -45V-1L15 18Z" fill="#bd7535" />
      <path d="M-14 -26L14 -45H26L-2 -26V18H-14Z" fill="#f5c277" />
      <path d="M-14 -26L14 -45H26L-2 -26" fill="#ffe8be" />
      <path d="M-41 -26H15L43 -45" stroke="#ffe3ab" fill="none" />
      <path
        d="M-12 -45L-41 -26V18H15L43 -1V-45Z"
        stroke="#f5c880"
        strokeWidth=".8"
        fill="none"
      />
      <path d="M-35 -10H-14V6H-35Z" fill="#f7f3eb" />
      {ticks(9).map((i) => (
        <path
          key={i}
          d={`M${-33 + i * 2} -7v8`}
          stroke="#47321d"
          strokeWidth={i % 3 === 0 ? 1.7 : 0.8}
        />
      ))}
      <path d="M-33 3H-22" stroke="#665141" strokeWidth="1" />
      <g transform="matrix(1,-.65,0,1,0,0)" fill="#693d21">
        <path d="M22 15v-10h-2l4 -5 4 5h-2v10zm10 0v-10h-2l4 -5 4 5h-2v10zM20 17h18v2H20z" />
      </g>
    </g>
  );
}
function Gate({
  x,
  front = false,
  active = false,
}: {
  x: number;
  front?: boolean;
  active?: boolean;
}) {
  return (
    <g transform={cell(x, 0)}>
      {!front ? (
        <>
          <rect x="23" y="79" width="14" height="88" fill="#60788e" />
          <path
            d="M-40 115L31 76V165L-40 204Z"
            fill="url(#scan)"
            opacity={active ? 1 : 0.4}
          />
          <path
            d="M-40 204L31 165"
            stroke="#56eefb"
            strokeWidth="3"
            filter="url(#glow)"
          />
        </>
      ) : (
        <>
          <path d="M-45 114L20 72H35L-30 114Z" fill="#d7e2ec" />
          <path d="M-29 114L35 72V85L-29 128Z" fill="#647d99" />
          <rect x="-45" y="114" width="16" height="97" fill="url(#steel)" />
          <rect x="-44" y="114" width="14" height="12" fill="#ebf1f7" />
          <path
            d="M-29 127L35 85"
            stroke={active ? "#7dffff" : "#4bdde6"}
            strokeWidth="3"
            filter="url(#glow)"
          />
          <path d="M-29 127L35 85" stroke="#8ff9fd" strokeWidth="1.5" />
          <rect
            x="-47"
            y="186"
            width="20"
            height="29"
            rx="2"
            fill="#273751"
            stroke="#8ba0b9"
          />
          <rect x="-43" y="190" width="12" height="8" rx="1" fill="#00d6c1" />
          <path d="M-43 203H-34M-43 206H-34" stroke="#b2c8e1" />
        </>
      )}
    </g>
  );
}
const Factory = memo(function Factory() {
  return (
    <>
      <defs>
        <pattern
          id="grid"
          width="116"
          height="58"
          patternUnits="userSpaceOnUse"
        >
          <path
            d="M0 0L116 58M0 58L116 0"
            stroke="#97b3d3"
            opacity=".13"
            strokeWidth=".8"
          />
        </pattern>
        <pattern
          id="hazard"
          width="15"
          height="10"
          patternUnits="userSpaceOnUse"
          patternTransform="skewX(-30)"
        >
          <rect width="8" height="10" fill="#f8bb54" />
        </pattern>
        <linearGradient id="steel">
          <stop stopColor="#8fa2bb" />
          <stop offset=".35" stopColor="#bfd2e6" />
          <stop offset=".4" stopColor="#738aa6" />
          <stop offset="1" stopColor="#3c516d" />
        </linearGradient>
        <linearGradient id="rail" x2="0" y2="1">
          <stop stopColor="#aabed5" />
          <stop offset=".1" stopColor="#8396b0" />
          <stop offset=".55" stopColor="#51647f" />
          <stop offset=".6" stopColor="#455871" />
          <stop offset="1" stopColor="#21344d" />
        </linearGradient>
        <linearGradient id="carton" x2="0" y2="1">
          <stop stopColor="#edac5d" />
          <stop offset="1" stopColor="#d48c41" />
        </linearGradient>
        <linearGradient id="scan" x2="0" y2="1">
          <stop stopColor="#45edff" stopOpacity=".72" />
          <stop offset="1" stopColor="#3cd9ff" stopOpacity=".16" />
        </linearGradient>
        <filter id="blur" x="-60%" y="-100%" width="220%" height="300%">
          <feGaussianBlur stdDeviation="6" />
        </filter>
        <filter id="glow" x="-100%" y="-300%" width="300%" height="700%">
          <feGaussianBlur stdDeviation="2.8" />
        </filter>
      </defs>
      <rect width="840" height="340" fill="url(#grid)" />
      <g stroke="#8197af" strokeWidth="1" opacity=".36">
        {ticks(7).map((i) => (
          <path
            key={i}
            d={`M${i * 116 + 53} 29h10m-5 -4v8 m0 111v-8m-5 4h10m-5 120v-8m-5 4h10`}
          />
        ))}
      </g>
      <g
        opacity=".55"
        stroke="#030919"
        filter="url(#blur)"
        strokeWidth="54"
        fill="none"
      >
        <path d="M62 247H504L716 142M506 244l176 63" />
      </g>
      <Wheel x={715} y={105} />
      <Wheel x={606} y={148} />
      <Wheel x={693} y={262} />
      {[-1, 1].map((s) => (
        <g key={s} transform={`matrix(1 ${s * 0.4} 0 1 493 183)`}>
          <path d="M0 -38H212V58H0Z" fill="#1a2940" stroke="#93a9c0" />
          {ticks(15).map((i) => (
            <g key={i} transform={cell(i * 14, 0)}>
              <rect
                x="0"
                y="-37"
                width="13"
                height="72"
                fill="url(#steel)"
                opacity=".72"
              />
            </g>
          ))}
          <rect y="-43" width="215" height="9" fill="url(#rail)" />
          <rect
            y="33"
            width="215"
            height="22"
            fill="url(#rail)"
            stroke="#32485e"
          />
          <rect y="34" width="215" height="2" fill="#bbcfe1" />
          <path
            d="M77 -6l9 6 -9 6m12 -12l9 6 -9 6"
            stroke="#e7edf6"
            strokeWidth="3"
            fill="none"
          />
          {ticks(9).map((i) => (
            <circle key={i} cx={i * 24 + 8} cy="41" r="1.7" fill="#1b2d43" />
          ))}
        </g>
      ))}
      {[80, 222, 391, 487].map((i) => (
        <Wheel key={i} x={i} y={216} />
      ))}
      <path d="M44 205L105 156H539L489 205Z" fill="#384f6b" stroke="#acbdce" />
      <path d="M102 154H546L540 162H93Z" fill="#839bb3" />
      <path d="M93 162H540V169H85Z" fill="#485f77" />
      <path d="M41 205L93 169H541L487 205Z" fill="#344960" />
      {ticks(28).map((i) => (
        <path
          key={i}
          d={`M${i * 16 + 43} 205l51 -36`}
          stroke="#101f31"
          strokeWidth="2"
        />
      ))}
      <rect
        x="39"
        y="203"
        width="455"
        height="28"
        rx="4"
        fill="url(#rail)"
        stroke="#32445b"
      />
      <path d="M40 204H493M43 223H492" stroke="#baccdb" strokeWidth="1.6" />
      <path d="M487 204L541 166V191L491 230Z" fill="#2e405a" stroke="#657f98" />
      {ticks(19).map((i) => (
        <circle
          key={i}
          cx={i * 24 + 52}
          cy="212"
          r="2.2"
          stroke="#a0b0c2"
          fill="#24344b"
        />
      ))}
      {[60, 400].map((x) => (
        <rect key={x} x={x} y="216" width="70" height="6" fill="url(#hazard)" />
      ))}
      <rect
        x="265"
        y="203"
        width="80"
        height="34"
        rx="4"
        stroke="#a6b7ca"
        fill="#344962"
      />
      <rect x="270" y="207" width="70" height="23" rx="2" fill="#152338" />
      <circle cx="280" cy="219" r="3" fill="#56e5af" />
      {ticks(5).map((i) => (
        <rect
          key={i}
          x={294 + i * 8}
          y="212"
          width="4"
          height="13"
          rx="1"
          fill="#5a7087"
        />
      ))}
      <rect
        x="425"
        y="139"
        width="53"
        height="28"
        rx="5"
        fill="url(#rail)"
        stroke="#8ea6bf"
      />
      <path d="M425 139l12 -9h52l-11 9Z" fill="#9fb5cb" />
      <path d="M478 167l11 -9v-28l-11 9Z" fill="#253952" />
      <rect x="432" y="146" width="38" height="8" rx="2" fill="#14273c" />
      <rect x="434" y="148" width="10" height="4" fill="#84edb1" />
      <g
        fontSize="11"
        fontFamily="IBM Plex Mono"
        fill="#bfd2e6"
        letterSpacing="1"
      >
        <path
          d="M196 77V52H107M459 119V79H370"
          stroke="#839ab6"
          fill="none"
          strokeDasharray="3 3"
        />
        <circle cx="196" cy="77" r="3" fill="#68dcea" />
        <circle cx="459" cy="119" r="3" fill="#68dcea" />
        <text x="107" y="46">
          S1 · SENSOR
        </text>
        <text x="370" y="73">
          S2 · SORTER
        </text>
      </g>
    </>
  );
});
export default function Twin({
  phase,
  bin,
  parcel,
  observed,
}: {
  phase: number;
  bin: string;
  parcel: number;
  observed?: string;
}) {
  const route = bin === "A" ? -1 : 1;
  const x = phase < 0.8 ? 76 + phase * 520 : 492 + (phase - 0.8) * 1000;
  const y = phase < 0.8 ? 181 : 181 + route * (x - 492) * 0.4;
  return (
    <svg
      viewBox="0 0 840 340"
      className="twin"
      role="img"
      aria-label={`Virtual conveyor, parcel ${parcel}. ${observed ? "Sensor confirmed bin " + observed : "Awaiting bin reading"}`}
    >
      <Factory />
      <Gate x={173} active={Math.abs(x - 173) < 55} />
      {["A", "B"].map((k, i) => (
        <g key={k} transform={cell(740, i ? 270 : 78)}>
          <rect
            x="-13"
            y="-26"
            width="70"
            height="49"
            rx="6"
            fill="#19283e"
            stroke={observed === k ? "#9a91ff" : "#506079"}
            strokeWidth="1.5"
          />
          <circle
            cx="0"
            cy="-1"
            r="3"
            fill={observed === k ? "#a39cff" : "#7b8fa7"}
          />
          <text x="9" y="4" fontSize="13" fill="#e4e9fa" fontWeight="600">
            Bin {k}
          </text>
        </g>
      ))}
      <Box x={x} y={y} />
      <Gate x={173} front active={Math.abs(x - 173) < 55} />
      <g transform={cell(Math.min(670, x), y - 69)}>
        <rect
          x="-28"
          y="-16"
          width="56"
          height="22"
          rx="5"
          fill="#7662eb"
          stroke="#b7acff"
        />
        <text
          textAnchor="middle"
          y="-1"
          fontFamily="IBM Plex Mono"
          fontSize="12"
          fill="white"
        >
          #{String(parcel).padStart(3, "0")}
        </text>
        <path d="M0 6V20" stroke="#b5a6ff" />
      </g>
    </svg>
  );
}
