/** Format an amount in VND with thousands separators, for example 16000000 -> "16,000,000 VND". */
export function formatVnd(amount: number): string {
  return `${new Intl.NumberFormat("en-US").format(amount)} VND`;
}
