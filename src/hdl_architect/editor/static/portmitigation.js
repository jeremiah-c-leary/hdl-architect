// HA 2: how a part copes with a crossing into one of its asynchronous ports
// (the user, 2026-12-11): said once on the port, for every crossing into it.
//
//   port Interrupt_0 : BitIn {
//       @Asynchronous { mitigation = CdcMitigation::synchronizer;
//                       reason = "The GIC synchronizes each interrupt input."; }
//   }
//
// The two fields are shown where the port's clock is chosen ([Port usages]);
// a crossing into it shows them read only, with a link here (the user,
// 2026-12-11: a crossing does not change the part). The change is an operation
// (core/synchronous_ops.py, set_port_mitigation).
import * as dom from "./dom.js";
import * as store from "./store.js";

const ASYNCHRONOUS = "Asynchronous";

/** The kinds, in the list's order. */
export const MITIGATIONS = [
  "synchronizer",
  "oversampled",
  "handshake",
  "fifo",
  "other",
];

/** {kind, reason}: kind "" when the port does not say; null when it is not asynchronous. */
export function mitigationOf(port) {
  const applied = (port.metadata || []).find(
    (each) => each.type.split("::").pop() === ASYNCHRONOUS,
  );
  if (!applied) return null;
  const values = applied.values || {};
  return { kind: literalOf(values.mitigation), reason: values.reason || "" };
}

/** "CdcMitigation::fifo" -> "fifo"; none: "". */
function literalOf(value) {
  const text = value && typeof value === "object" ? value.expr : value;
  return text ? String(text).split("::").at(-1) : "";
}

/** The list and the reason of part def `defName`'s port `port` (a port usage). */
export function mitigationFields(defName, port) {
  const current = mitigationOf(port) || { kind: "", reason: "" };
  const select = dom.element("select");
  select.dataset.mitigation = port.name;
  select.append(new Option("— none —", ""));
  for (const kind of MITIGATIONS) select.append(new Option(kind, kind));
  select.value = current.kind;
  const reason = dom.input("why it makes the crossing safe", current.reason);
  reason.dataset.mitigationReason = port.name;
  const save = () =>
    saveMitigation(defName, port.name, {
      mitigation: select.value || null,
      reason: reason.value,
    });
  select.onchange = save;
  reason.onchange = save;
  const holder = dom.element("span", "cdc-mitigation");
  holder.append(select, reason);
  return holder;
}

function saveMitigation(defName, portName, values) {
  return store.applyOp("set_port_mitigation", {
    def: defName,
    port: portName,
    ...values,
  });
}
