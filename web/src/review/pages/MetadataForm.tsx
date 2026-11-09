import type { ReactNode } from "react";
import type { DocField, LineItem } from "../../lib/types";

const LINE_ITEM_KEYS = ["description", "quantity", "unitPrice", "vatRate", "amount"] as const;

function isLineItemArray(value: unknown): value is LineItem[] {
  return Array.isArray(value) && value.every((item) => item && typeof item === "object");
}

function fieldInputClass(field: DocField): string {
  return `input input-bordered w-full ${field.required ? "input-primary" : ""}`;
}

// `description` is written for the extraction model and is far too detailed for
// a reviewer, so the form shows the short, user-facing `hint` instead.
function FieldHint({ hint }: { hint: string }) {
  return (
    <p className="mt-1 text-xs leading-relaxed text-base-content/60 whitespace-normal break-words">
      {hint}
    </p>
  );
}

function renderScalarInput(
  field: DocField,
  value: unknown,
  onChange: (next: string) => void,
  disabled?: boolean,
): ReactNode {
  const current = value == null ? "" : String(value);
  switch (field.type) {
    case "date":
      return (
        <input
          type="date"
          className={fieldInputClass(field)}
          value={current}
          disabled={disabled}
          onChange={(e) => onChange(e.target.value)}
        />
      );
    case "email":
      return (
        <input
          type="email"
          className={fieldInputClass(field)}
          value={current}
          disabled={disabled}
          onChange={(e) => onChange(e.target.value)}
        />
      );
    case "number":
    case "currency":
      return (
        <input
          type="text"
          inputMode="decimal"
          className={fieldInputClass(field)}
          value={current}
          disabled={disabled}
          onChange={(e) => onChange(e.target.value)}
        />
      );
    default:
      return (
        <input
          type="text"
          className={fieldInputClass(field)}
          value={current}
          disabled={disabled}
          onChange={(e) => onChange(e.target.value)}
        />
      );
  }
}

interface Props {
  fields: DocField[];
  metadata: Record<string, unknown>;
  onChange: (metadata: Record<string, unknown>) => void;
  disabled?: boolean;
}

export function MetadataForm({ fields, metadata, onChange, disabled }: Props) {
  const setScalar = (key: string, value: string) => {
    onChange({ ...metadata, [key]: value });
  };

  const setLineItems = (items: LineItem[]) => {
    onChange({ ...metadata, lineItems: items });
  };

  return (
    <div className="grid grid-cols-1 gap-4">
      {fields.map((field) => {
        if (field.type === "line_items") {
          const value = metadata[field.field];
          const items = isLineItemArray(value) ? value : [];
          return (
            <LineItemsEditor
              key={field.field}
              field={field}
              items={items}
              onChange={setLineItems}
              disabled={disabled}
            />
          );
        }
        return (
          <div key={field.field} className="form-control">
            <label className="label">
              <span className="label-text">
                {field.label}
                {field.required && <span className="text-error"> *</span>}
              </span>
            </label>
            {renderScalarInput(
              field,
              metadata[field.field],
              (next) => setScalar(field.field, next),
              disabled,
            )}
            {field.hint && <FieldHint hint={field.hint} />}
          </div>
        );
      })}
    </div>
  );
}

function LineItemsEditor({
  field,
  items,
  onChange,
  disabled,
}: {
  field: DocField;
  items: LineItem[];
  onChange: (items: LineItem[]) => void;
  disabled?: boolean;
}) {
  const update = (index: number, key: (typeof LINE_ITEM_KEYS)[number], value: string) => {
    const next = items.map((item, i) =>
      i === index ? { ...item, [key]: value } : item,
    );
    onChange(next);
  };

  const addRow = () =>
    onChange([...items, { description: "", quantity: "", unitPrice: "", vatRate: "", amount: "" }]);

  const removeRow = (index: number) => onChange(items.filter((_, i) => i !== index));

  return (
    <div className="form-control">
      <label className="label">
        <span className="label-text">{field.label}</span>
      </label>
      <div className="overflow-x-auto rounded-box border border-base-300">
        <table className="table table-sm">
          <thead>
            <tr>
              {LINE_ITEM_KEYS.map((key) => (
                <th key={key}>{key}</th>
              ))}
              <th></th>
            </tr>
          </thead>
          <tbody>
            {items.map((item, index) => (
              <tr key={index}>
                {LINE_ITEM_KEYS.map((key) => (
                  <td key={key}>
                    <input
                      type="text"
                      className="input input-bordered input-sm w-full"
                      value={item[key] ?? ""}
                      disabled={disabled}
                      onChange={(e) => update(index, key, e.target.value)}
                    />
                  </td>
                ))}
                <td>
                  {!disabled && (
                    <button
                      className="btn btn-ghost btn-xs text-error"
                      onClick={() => removeRow(index)}
                    >
                      ✕
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!disabled && (
        <button className="btn btn-outline btn-sm mt-2" onClick={addRow}>
          + Add line item
        </button>
      )}
    </div>
  );
}