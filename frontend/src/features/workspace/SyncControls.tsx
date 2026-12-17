import { type ReactNode, useEffect, useRef } from "react";

export function SyncInput({
  value,
  onValueChange,
  onEnterKey,
  ...rest
}: Omit<React.InputHTMLAttributes<HTMLInputElement>, "value" | "onChange" | "type"> & {
  type?: string;
  value: string | number;
  onValueChange: (next: string, el: HTMLInputElement) => void;
  onEnterKey?: (val: string) => void;
}) {
  const ref = useRef<HTMLInputElement | null>(null);
  const cbRef = useRef(onValueChange);
  cbRef.current = onValueChange;

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (document.activeElement !== el) {
      el.value = String(value ?? "");
    }
  }, [value]);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const handler = () => cbRef.current(el.value, el);
    el.addEventListener("change", handler);
    return () => el.removeEventListener("change", handler);
  }, []);

  return (
    <input
      ref={ref}
      defaultValue={value}
      onKeyDown={(e) => {
        if (e.key === "Enter" && onEnterKey && ref.current) {
          e.preventDefault();
          onEnterKey(ref.current.value);
        }
      }}
      {...rest}
    />
  );
}

export function SyncTextarea({
  value,
  onValueChange,
  ...rest
}: Omit<React.TextareaHTMLAttributes<HTMLTextAreaElement>, "value" | "onChange"> & {
  value: string;
  onValueChange: (next: string, el: HTMLTextAreaElement) => void;
}) {
  const ref = useRef<HTMLTextAreaElement | null>(null);
  const cbRef = useRef(onValueChange);
  cbRef.current = onValueChange;

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (document.activeElement !== el) {
      el.value = String(value ?? "");
    }
  }, [value]);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const handler = () => cbRef.current(el.value, el);
    el.addEventListener("change", handler);
    return () => el.removeEventListener("change", handler);
  }, []);

  return <textarea ref={ref} defaultValue={value} {...rest} />;
}

export function SyncSelect({
  value,
  onValueChange,
  children,
  ...rest
}: Omit<React.SelectHTMLAttributes<HTMLSelectElement>, "value" | "onChange"> & {
  value: string;
  onValueChange: (next: string, el: HTMLSelectElement) => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLSelectElement | null>(null);
  const cbRef = useRef(onValueChange);
  cbRef.current = onValueChange;

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.value = String(value ?? "");
  }, [value, children]);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const handler = () => cbRef.current(el.value, el);
    el.addEventListener("change", handler);
    return () => el.removeEventListener("change", handler);
  }, []);

  return (
    <select ref={ref} defaultValue={value} {...rest}>
      {children}
    </select>
  );
}

export function SyncCheckbox({
  checked,
  onCheckedChange,
  ...rest
}: Omit<React.InputHTMLAttributes<HTMLInputElement>, "checked" | "onChange" | "type"> & {
  checked: boolean;
  onCheckedChange: (next: boolean, el: HTMLInputElement) => void;
}) {
  const ref = useRef<HTMLInputElement | null>(null);
  const cbRef = useRef(onCheckedChange);
  cbRef.current = onCheckedChange;

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.checked = Boolean(checked);
  }, [checked]);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const handler = () => cbRef.current(el.checked, el);
    el.addEventListener("change", handler);
    return () => el.removeEventListener("change", handler);
  }, []);

  return <input ref={ref} type="checkbox" defaultChecked={checked} {...rest} />;
}
