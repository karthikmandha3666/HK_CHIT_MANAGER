/** Format an exact decimal string (e.g. "500000.00") in Indian Rupee grouping without floats. */
export function formatInr(decimalStr: string | null | undefined): string {
  if (!decimalStr) return "₹0";
  const cleaned = decimalStr.trim();
  const isNeg = cleaned.startsWith("-");
  const unsigned = isNeg ? cleaned.slice(1) : cleaned;
  const [intRaw = "0", decRaw = "00"] = unsigned.split(".");
  const grouped = BigInt(intRaw || "0").toLocaleString("en-IN");
  const dec = decRaw.padEnd(2, "0").slice(0, 2);
  const suffix = dec === "00" ? "" : `.${dec}`;
  return `${isNeg ? "-" : ""}₹${grouped}${suffix}`;
}

/** Format ISO YYYY-MM-DD date into DD MMM YYYY (e.g. 15 Dec 2026) per Stitch system rules. */
export function formatDateShort(isoDate: string | null | undefined): string {
  if (!isoDate) return "—";
  const parts = isoDate.split("T")[0]?.split("-");
  if (!parts || parts.length !== 3) return isoDate;
  const [y, m, d] = parts;
  const months = [
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
  ];
  const monthIdx = Number(m) - 1;
  if (monthIdx < 0 || monthIdx > 11) return isoDate;
  return `${Number(d).toString().padStart(2, "0")} ${months[monthIdx]} ${y}`;
}

/** Format an ISO datetime string into compact DD MMM YYYY, HH:MM local time. */
export function formatDateTime(isoDateTime: string | null | undefined): string {
  if (!isoDateTime) return "—";
  const parsed = new Date(isoDateTime);
  if (Number.isNaN(parsed.getTime())) return formatDateShort(isoDateTime);
  const datePart = formatDateShort(isoDateTime);
  const hh = parsed.getHours().toString().padStart(2, "0");
  const mm = parsed.getMinutes().toString().padStart(2, "0");
  return `${datePart}, ${hh}:${mm}`;
}
