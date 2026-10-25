import { useContext } from "react";
// mobx store
import { StoreContext } from "@/lib/store-context";
// types
import type { IPerformanceStore } from "@/store/performance.store";

export const usePerformance = (): IPerformanceStore => {
  const context = useContext(StoreContext);
  if (context === undefined) throw new Error("usePerformance must be used within StoreProvider");
  return context.performance;
};
