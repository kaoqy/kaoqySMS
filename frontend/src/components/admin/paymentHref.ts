/** Payment links come from an external gateway. Never navigate to a non-web URL. */
export function paymentHref(value: string | null | undefined): string | undefined {
  if (!value) return undefined
  try {
    const url = new URL(value)
    // Validate the scheme without rebuilding the signed gateway query string.
    if (url.protocol === 'https:' && !url.username && !url.password) return value
  } catch {
    // An invalid URL is treated as missing and cannot be opened or copied.
  }
  return undefined
}
