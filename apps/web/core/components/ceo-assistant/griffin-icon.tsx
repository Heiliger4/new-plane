import type { SVGProps } from "react";

/**
 * Griffin's mark: the head of a griffin (half eagle, half lion, like Eaglelion's logo) in profile, with the
 * eagle's hooked beak, a lion's ear tuft and mane. Drawn like the other line icons, in the current text colour.
 */
export function GriffinIcon(props: SVGProps<SVGSVGElement> & { strokeWidth?: number }) {
  const { strokeWidth = 1.75, ...rest } = props;
  return (
    <svg
      viewBox="0 0 24 24"
      width="1em"
      height="1em"
      fill="none"
      stroke="currentColor"
      strokeWidth={strokeWidth}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden
      {...rest}
    >
      <path d="M6 21C5 16 6 11 9.5 8.5C12 6.7 15.5 6.3 18 7.5C20.3 8.6 21.5 10.6 21 13C20.4 12 19.5 11.6 18.5 11.8L16 12.2C16.6 14.5 15.6 17.5 13 19.5" />
      <path d="M10.2 8L8.8 3.8L12.6 6.9" />
      <path d="M14.4 9.4L17.2 8.9" />
      <path d="M9.2 12.6C10.7 13.3 11.6 14.6 12 16.3" />
      <path d="M7.9 16.2C9 16.8 9.8 17.8 10.1 19.2" />
      <circle cx="15.9" cy="10.3" r="0.85" fill="currentColor" stroke="none" />
    </svg>
  );
}
