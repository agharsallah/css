export const motion = {
  duration: {
    instant: "100ms",
    fast: "150ms",
    short: "200ms",
    base: "250ms",
    medium: "300ms",
    slow: "400ms",
    long: "500ms",
  },
  easing: {
    linear: "linear",
    standard: "cubic-bezier(0.4, 0, 0.2, 1)",
    decelerate: "cubic-bezier(0, 0, 0.2, 1)",
    accelerate: "cubic-bezier(0.4, 0, 1, 1)",
    mycss: "cubic-bezier(0.39, 0.575, 0.565, 1)",
    hoverBounce: "cubic-bezier(0.34, 1.56, 0.64, 1)",
    bounce: "cubic-bezier(0.52, 1.99, 0.69, 1.62)",
  },
  offset: {
    hoverLift: "-8px",
    hoverDrop: "8px",
  },
} as const;

export type Motion = typeof motion;
