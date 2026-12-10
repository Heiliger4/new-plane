// plane imports
import type { TFilterProperty } from "@plane/types";
import { EQUALITY_OPERATOR, COLLECTION_OPERATOR } from "@plane/types";
// local imports
import type { TCreateFilterConfigParams, IFilterIconConfig, TCreateFilterConfig } from "../../../rich-filters";
import { createFilterConfig, getMultiSelectConfig, createOperatorConfigEntry } from "../../../rich-filters";

/** A project workflow step, as the filter lists it */
export type TWorkflowStepFilterOption = { id: string; name: string };

/**
 * Workflow step filter specific params
 */
export type TCreateWorkflowStepFilterParams = TCreateFilterConfigParams &
  IFilterIconConfig<undefined> & {
    steps: TWorkflowStepFilterOption[];
    /** the filter's name: "State group" where the steps replace the state groups */
    label?: string;
  };

export const getWorkflowStepMultiSelectConfig = (params: TCreateWorkflowStepFilterParams) =>
  getMultiSelectConfig<TWorkflowStepFilterOption, string, undefined>(
    {
      items: params.steps,
      getId: (step) => step.id,
      getLabel: (step) => step.name,
      getValue: (step) => step.id,
      getIconData: () => undefined,
    },
    {
      singleValueOperator: EQUALITY_OPERATOR.EXACT,
      ...params,
    },
    {
      ...params,
    }
  );

/**
 * Get the workflow step filter config: work items whose state belongs to one of the steps
 * @param key - The filter key to use
 */
export const getWorkflowStepFilterConfig =
  <P extends TFilterProperty>(key: P): TCreateFilterConfig<P, TCreateWorkflowStepFilterParams> =>
  (params: TCreateWorkflowStepFilterParams) =>
    createFilterConfig<P>({
      id: key,
      ...params,
      label: params.label ?? "Workflow step",
      icon: params.filterIcon,
      supportedOperatorConfigsMap: new Map([
        createOperatorConfigEntry(COLLECTION_OPERATOR.IN, params, (updatedParams) =>
          getWorkflowStepMultiSelectConfig(updatedParams)
        ),
      ]),
    });
