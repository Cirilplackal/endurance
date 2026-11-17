// Select: Radix Select (behaviour only) styled with the design tokens. Works by keyboard alone.
"use client";

import * as RadixSelect from "@radix-ui/react-select";
import { Check, ChevronDown } from "lucide-react";

/** One choice: the value sent and the text shown. */
export interface SelectOption {
  value: string;
  label: string;
}

/** A labelled single choice. `id` ties the trigger to its `<label htmlFor>`. */
export function Select({
  id,
  value,
  onValueChange,
  options,
  ariaLabelledBy,
}: {
  id: string;
  value: string;
  onValueChange: (value: string) => void;
  options: readonly SelectOption[];
  ariaLabelledBy?: string;
}) {
  return (
    <RadixSelect.Root value={value} onValueChange={onValueChange}>
      <RadixSelect.Trigger
        id={id}
        aria-labelledby={ariaLabelledBy}
        className="flex h-7 w-full items-center justify-between gap-2 rounded-control border border-line-strong bg-raised px-2 text-left text-ink-1 outline-none transition-colors duration-[120ms] focus-visible:ring-1 focus-visible:ring-signal-select"
      >
        <RadixSelect.Value />
        <RadixSelect.Icon className="text-ink-3">
          <ChevronDown size={16} strokeWidth={1.5} aria-hidden />
        </RadixSelect.Icon>
      </RadixSelect.Trigger>
      <RadixSelect.Portal>
        <RadixSelect.Content
          position="popper"
          sideOffset={4}
          className="z-50 w-(--radix-select-trigger-width) rounded-window border border-line bg-overlay py-1"
        >
          <RadixSelect.Viewport>
            {options.map((option) => (
              <RadixSelect.Item
                key={option.value}
                value={option.value}
                className="flex h-7 cursor-default items-center justify-between gap-2 px-2 text-ink-1 outline-none data-[highlighted]:bg-raised"
              >
                <RadixSelect.ItemText>{option.label}</RadixSelect.ItemText>
                <RadixSelect.ItemIndicator>
                  <Check size={16} strokeWidth={1.5} aria-hidden />
                </RadixSelect.ItemIndicator>
              </RadixSelect.Item>
            ))}
          </RadixSelect.Viewport>
        </RadixSelect.Content>
      </RadixSelect.Portal>
    </RadixSelect.Root>
  );
}
