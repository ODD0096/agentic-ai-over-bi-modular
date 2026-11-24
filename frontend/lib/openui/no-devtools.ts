/* @openuidev/devtools, as ECL Narrator has it: nothing.
   react-lang mounts an inspect widget in development whose code comes from a public CDN;
   next.config.ts aliases the package to this module so no build loads or reaches it. */
export function OpenUIDevtools(): null {
	return null;
}

export default OpenUIDevtools;
