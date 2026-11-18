import * as React from "react";

import type { ISvgIcons } from "../type";

/** A pause sign: work in an On Hold state is paused, not done. */
export function OnHoldGroupIcon({
  className = "",
  color = "#A855F7",
  height = "20",
  width = "20",
  ...rest
}: ISvgIcons) {
  return (
    <svg
      height={height}
      width={width}
      className={className}
      viewBox="0 0 16 16"
      xmlns="http://www.w3.org/2000/svg"
      {...rest}
    >
      <path
        fillRule="evenodd"
        clipRule="evenodd"
        d="M8 15C11.866 15 15 11.866 15 8C15 4.13401 11.866 1 8 1C4.13401 1 1 4.13401 1 8C1 11.866 4.13401 15 8 15ZM6.25 5C5.83579 5 5.5 5.33579 5.5 5.75V10.25C5.5 10.6642 5.83579 11 6.25 11C6.66421 11 7 10.6642 7 10.25V5.75C7 5.33579 6.66421 5 6.25 5ZM9.75 5C9.33579 5 9 5.33579 9 5.75V10.25C9 10.6642 9.33579 11 9.75 11C10.1642 11 10.5 10.6642 10.5 10.25V5.75C10.5 5.33579 10.1642 5 9.75 5Z"
        fill={color}
      />
    </svg>
  );
}
