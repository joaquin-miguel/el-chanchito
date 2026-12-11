import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

/** Merge conditional Tailwind classes while resolving utility conflicts safely. */
export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}
