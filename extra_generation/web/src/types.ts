// The Visual contract, as TypeScript. Mirrors ../../schema/visual.schema.json: change both together.
// Every string is plain text from an LLM: the renderers set it with textContent, never as HTML.

export type Unit = "CHF" | "%" | "none";

export interface Source {
  title: string;
  url: string; // https:// only
}

export interface Reference {
  value: number;
  label: string;
}

export interface Series {
  name: string;
  values: number[];
}

interface AxisChart {
  unit: Unit;
  x_label?: string;
  y_label?: string;
  categories: string[];
  series: Series[];
  highlight?: string;
  references?: Reference[];
}

export interface BarChart extends AxisChart {
  type: "bar";
  stacked?: boolean;
}

export interface LineChart extends AxisChart {
  type: "line";
}

export interface DonutChart {
  type: "donut";
  unit: Unit;
  segments: { label: string; value: number }[];
  center_label?: string;
}

export type Chart = BarChart | LineChart | DonutChart;

interface Common {
  version: 1;
  locale: string;
  title: string;
  alt: string;
  sources?: Source[];
}

export interface ChartVisual extends Common {
  kind: "chart";
  subtitle?: string;
  chart: Chart;
  takeaway?: string;
}

export interface Column {
  title: string;
  points: string[];
}

export type Slide =
  | { layout: "title"; heading: string; subheading?: string; say?: string }
  | { layout: "bullets"; heading: string; bullets: string[]; say?: string }
  | { layout: "steps"; heading: string; steps: { title: string; text: string }[]; say?: string }
  | { layout: "stat"; heading: string; value: string; caption: string; say?: string }
  | { layout: "compare"; heading: string; left: Column; right: Column; say?: string }
  | { layout: "chart"; heading: string; chart: Chart; caption?: string; say?: string };

export interface SlidesVisual extends Common {
  kind: "slides";
  slides: Slide[];
}

export type Visual = ChartVisual | SlidesVisual;
