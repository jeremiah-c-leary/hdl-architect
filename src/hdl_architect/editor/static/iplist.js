// HA 2: the IP folders and the IP in them (IP mode; the user, 2026-12-04),
// from the server (GET /api/ip): the [ip] paths in ha.toml, and every model
// file under them with its group, e.g.
//
//   { roots: [{folder: "ip"}],
//     ips: [{file: "ip/xbar/axi_xbar/axi_xbar.json",
//            folder: "ip/xbar/axi_xbar", group: "xbar"}] }

/** The last list fetched; null until the first answer. */
let latest = null;

export function latestList() {
  return latest;
}

/** Fetch the list again; resolves to it. */
export async function refreshList() {
  const answer = await fetch("/api/ip");
  latest = await answer.json();
  return latest;
}

/** The groups already used (folders between an IP path and the IPs). */
export function groupsInUse(list) {
  const groups = new Set(
    list.ips.map((folder) => folder.group).filter(Boolean),
  );
  return [...groups].sort();
}
