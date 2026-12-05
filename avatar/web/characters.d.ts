// Types of characters.js.

export interface AvatarFile {
  url: string;
  baseline?: Record<string, unknown>;
  retarget?: Record<string, unknown>;
  /** scale of the arm joints' position (narrower shoulders), e.g. 0.85 */
  shoulders?: number;
}

export interface Character {
  label: string;
  body: "F" | "M";
  candidates: AvatarFile[];
  greeting: string;
}

export function characters(base?: string, opts?: { toon?: boolean }): Record<string, Character>;
export function animations(base?: string): Record<"idle", string>;
export function exists(url: string): Promise<boolean>;
export function findCharacters(chars: Record<string, Character>): Promise<Record<string, AvatarFile>>;
export function findAnimations(anims: Record<string, string>): Promise<Record<string, string>>;
export function webglAvailable(): boolean;
