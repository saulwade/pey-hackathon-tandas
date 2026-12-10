import { C, FONT } from "../theme";

/** Marco de celular limpio (sin marca), pantalla 390x844 escalable. */
export const Phone: React.FC<{
  children: React.ReactNode;
  style?: React.CSSProperties;
}> = ({ children, style }) => (
  <div
    style={{
      position: "absolute",
      width: 430,
      height: 884,
      borderRadius: 64,
      background: "#141210",
      padding: 20,
      boxShadow:
        "0 60px 120px rgba(30,27,24,.22), 0 18px 40px rgba(30,27,24,.16), inset 0 0 0 2px #2c2824",
      ...style,
    }}
  >
    <div
      style={{
        position: "relative",
        width: 390,
        height: 844,
        borderRadius: 46,
        overflow: "hidden",
        background: C.bg,
        fontFamily: FONT,
        color: C.ink,
      }}
    >
      {children}
      {/* isla dinámica */}
      <div
        style={{
          position: "absolute",
          top: 12,
          left: 140,
          width: 110,
          height: 32,
          borderRadius: 20,
          background: "#141210",
        }}
      />
    </div>
  </div>
);

/** Encabezado guinda con ondas, como el de la app. */
export const AppHeader: React.FC = () => (
  <div style={{ position: "relative", height: 112, background: C.brand }}>
    <div
      style={{
        position: "absolute",
        bottom: 22,
        left: 26,
        color: "#fff",
        fontWeight: 800,
        fontSize: 24,
        letterSpacing: -0.3,
        display: "flex",
        alignItems: "center",
        gap: 10,
      }}
    >
      <Logo size={30} color="#fff" />
      Tanda <span style={{ fontWeight: 900 }}>Clara</span>
    </div>
    <div
      style={{
        position: "absolute",
        bottom: -10,
        left: 0,
        right: 0,
        height: 20,
        backgroundImage: `radial-gradient(circle at 10px 0, ${C.brand} 10px, transparent 10.5px)`,
        backgroundSize: "20px 20px",
      }}
    />
  </div>
);

/** Ícono: círculo de puntos (personas de la tanda) con palomita. */
export const Logo: React.FC<{ size: number; color: string; progress?: number }> = ({
  size,
  color,
  progress = 1,
}) => {
  const dots = 6;
  return (
    <svg width={size} height={size} viewBox="0 0 40 40">
      {Array.from({ length: dots }).map((_, i) => {
        const a = (i / dots) * Math.PI * 2 - Math.PI / 2;
        const show = Math.min(1, Math.max(0, progress * dots - i));
        return (
          <circle
            key={i}
            cx={20 + Math.cos(a) * 15}
            cy={20 + Math.sin(a) * 15}
            r={3.6 * show}
            fill={color}
          />
        );
      })}
      <path
        d="M13.5 20.5l4.5 4.5 8.5-9"
        stroke={color}
        strokeWidth={3.4}
        strokeLinecap="round"
        strokeLinejoin="round"
        fill="none"
        strokeDasharray={20}
        strokeDashoffset={20 * (1 - Math.min(1, Math.max(0, progress * 2 - 1)))}
      />
    </svg>
  );
};
