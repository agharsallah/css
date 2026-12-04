export const gradients = {
  brand: {
    primary: "linear-gradient(140deg, #00327d 0%, #00a4e0 100%)",
    primaryTricolor: "linear-gradient(to bottom right, #00327d 20%, #0078bb 70%, #00a4e0 100%)",
    primaryOverlay:
      "linear-gradient(to bottom right, rgba(0, 50, 125, 0.9) 20%, rgba(0, 120, 187, 0.9) 70%, rgba(0, 164, 224, 0.9) 100%)",
    secondary: "linear-gradient(140deg, #2e3b94 0%, #0065aa 100%)",
    light: "linear-gradient(140deg, #3f8bc0 0%, #3eb3e2 100%)",
  },
  ai: {
    sia: "linear-gradient(to top right, #454f9a 0%, #8c439d 100%)",
    purple: "linear-gradient(207.35deg, #8c439d -17.28%, #454f9a 86.39%)",
  },
  status: {
    success: "linear-gradient(to bottom left, #0e8411, #3ea325)",
    warning: "linear-gradient(to bottom left, #f89f1b, #ffc015)",
    error: "linear-gradient(to bottom left, #d53419, #ff1668)",
  },
} as const;

export type Gradients = typeof gradients;
