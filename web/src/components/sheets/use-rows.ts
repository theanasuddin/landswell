"use client";

import { useState } from "react";

/** One of several things that someone edits. Its ID stays the same when it moves. */
export type Row<T> = { id: number; value: T };

const asRows = <T>(values: T[]): Row<T>[] => values.map((value, id) => ({ id, value }));

/** A list that someone adds to, sorts and takes things out of. */
export function useRows<T extends object>(start: T[]) {
  const [rows, setRows] = useState(() => asRows(start));
  return {
    rows,
    values: rows.map(({ value }) => value),
    change(id: number, now: Partial<T>) {
      setRows((all) => all.map((row) => (row.id === id ? { id, value: { ...row.value, ...now } } : row)));
    },
    /** Returns the ID of the new one. */
    add(value: T): number {
      const id = Math.max(-1, ...rows.map((row) => row.id)) + 1;
      setRows([...rows, { id, value }]);
      return id;
    },
    move(id: number, step: -1 | 1) {
      const from = rows.findIndex((row) => row.id === id);
      setRows(rows.toSpliced(from, 1).toSpliced(from + step, 0, rows[from]));
    },
    remove(id: number) {
      setRows(rows.filter((row) => row.id !== id));
    },
    startOver(values: T[]) {
      setRows(asRows(values));
    },
  };
}
