import type { CatalogModel } from "../api";

export function CatalogOptions({ models }: { models: readonly CatalogModel[] }) {
  const groups = new Map<string, CatalogModel[]>();
  for (const model of models) {
    const label = model.family || model.series || "Altri modelli";
    const entries = groups.get(label) ?? [];
    entries.push(model);
    groups.set(label, entries);
  }
  return (
    <>
      {Array.from(groups.entries())
        .sort(([a], [b]) => a.localeCompare(b, "it", { numeric: true }))
        .map(([family, entries]) => (
          <optgroup key={family} label={family}>
            {entries.map((entry) => (
              <option
                key={[entry.brand, entry.model, entry.protocol].join("|")}
                value={entry.model}
              >
                {entry.model}
                {entry.mppt_count ? " - " + entry.mppt_count + " MPPT" : ""}
              </option>
            ))}
          </optgroup>
        ))}
    </>
  );
}
