import { action, makeObservable, observable, runInAction } from "mobx";
// plane imports
import type {
  IAwardImage,
  IDeveloperPointRule,
  IKPIDefinition,
  IKPIPerformanceLevel,
  IPerformanceSetting,
  IUnderperformanceFlag,
  TDeveloperPointRuleFormData,
  TEmployeeOfTheMonth,
  TIssueTimeTrackingResponse,
  TKPIDefinitionFormData,
  TKPIPerformanceLevelFormData,
  TKPIRewardType,
  TProjectStateTimers,
  TStateTimerFlag,
  TTimeOverridePayload,
} from "@plane/types";
// services
import { PerformanceService } from "@/services/performance.service";
// store
import type { CoreRootStore } from "./root.store";

type TFlagUpdate = Partial<
  Pick<IUnderperformanceFlag, "status" | "action_plan_notes" | "improvement_target" | "follow_up_date">
>;

export interface IPerformanceStore {
  // observables, keyed by workspace slug / project id / issue id
  spotlightMap: Record<string, TEmployeeOfTheMonth>;
  settingsMap: Record<string, IPerformanceSetting>;
  kpiMap: Record<string, IKPIDefinition[]>;
  pointRuleMap: Record<string, IDeveloperPointRule[]>;
  awardImageMap: Record<string, IAwardImage[]>;
  flagMap: Record<string, IUnderperformanceFlag[]>;
  stateTimerMap: Record<string, TProjectStateTimers>;
  issueTimeTrackingMap: Record<string, TIssueTimeTrackingResponse>;
  // spotlight
  fetchSpotlight: (workspaceSlug: string) => Promise<TEmployeeOfTheMonth>;
  // settings
  fetchSettings: (workspaceSlug: string) => Promise<IPerformanceSetting>;
  updateSettings: (workspaceSlug: string, data: Partial<IPerformanceSetting>) => Promise<IPerformanceSetting>;
  // kpis
  fetchKPIs: (workspaceSlug: string) => Promise<IKPIDefinition[]>;
  createKPI: (workspaceSlug: string, data: Partial<TKPIDefinitionFormData>) => Promise<IKPIDefinition>;
  updateKPI: (workspaceSlug: string, kpiId: string, data: Partial<TKPIDefinitionFormData>) => Promise<IKPIDefinition>;
  deleteKPI: (workspaceSlug: string, kpiId: string) => Promise<void>;
  createLevel: (
    workspaceSlug: string,
    kpiId: string,
    data: Partial<TKPIPerformanceLevelFormData>
  ) => Promise<IKPIPerformanceLevel>;
  updateLevel: (
    workspaceSlug: string,
    kpiId: string,
    levelId: string,
    data: Partial<TKPIPerformanceLevelFormData>
  ) => Promise<IKPIPerformanceLevel>;
  deleteLevel: (workspaceSlug: string, kpiId: string, levelId: string) => Promise<void>;
  createReward: (
    workspaceSlug: string,
    levelId: string,
    data: { reward_type: TKPIRewardType; reward_value: string }
  ) => Promise<void>;
  deleteReward: (workspaceSlug: string, levelId: string, rewardId: string) => Promise<void>;
  // point rules
  fetchPointRules: (workspaceSlug: string) => Promise<IDeveloperPointRule[]>;
  createPointRule: (workspaceSlug: string, data: Partial<TDeveloperPointRuleFormData>) => Promise<IDeveloperPointRule>;
  updatePointRule: (
    workspaceSlug: string,
    ruleId: string,
    data: Partial<TDeveloperPointRuleFormData>
  ) => Promise<IDeveloperPointRule>;
  deletePointRule: (workspaceSlug: string, ruleId: string) => Promise<void>;
  // award pictures
  fetchAwardImages: (workspaceSlug: string) => Promise<IAwardImage[]>;
  uploadAwardImage: (workspaceSlug: string, title: string, file: File) => Promise<IAwardImage>;
  addAwardImageUrl: (workspaceSlug: string, title: string, imageUrl: string) => Promise<IAwardImage>;
  updateAwardImage: (
    workspaceSlug: string,
    imageId: string,
    data: Partial<Pick<IAwardImage, "title" | "display_order" | "is_active">>
  ) => Promise<IAwardImage>;
  deleteAwardImage: (workspaceSlug: string, imageId: string) => Promise<void>;
  // flags
  fetchFlags: (workspaceSlug: string) => Promise<IUnderperformanceFlag[]>;
  updateFlag: (workspaceSlug: string, flagId: string, data: TFlagUpdate) => Promise<IUnderperformanceFlag>;
  // state timers
  fetchStateTimers: (workspaceSlug: string, projectId: string) => Promise<TProjectStateTimers>;
  updateStateTimer: (
    workspaceSlug: string,
    projectId: string,
    stateId: string,
    data: Partial<Pick<TStateTimerFlag, "is_timer_start" | "is_timer_stop">>
  ) => Promise<TProjectStateTimers>;
  // work item time tracking
  fetchIssueTimeTracking: (
    workspaceSlug: string,
    projectId: string,
    issueId: string
  ) => Promise<TIssueTimeTrackingResponse>;
  updateIssueTimeTracking: (
    workspaceSlug: string,
    projectId: string,
    issueId: string,
    data: TTimeOverridePayload
  ) => Promise<TIssueTimeTrackingResponse>;
}

export class PerformanceStore implements IPerformanceStore {
  spotlightMap: Record<string, TEmployeeOfTheMonth> = {};
  settingsMap: Record<string, IPerformanceSetting> = {};
  kpiMap: Record<string, IKPIDefinition[]> = {};
  pointRuleMap: Record<string, IDeveloperPointRule[]> = {};
  awardImageMap: Record<string, IAwardImage[]> = {};
  flagMap: Record<string, IUnderperformanceFlag[]> = {};
  stateTimerMap: Record<string, TProjectStateTimers> = {};
  issueTimeTrackingMap: Record<string, TIssueTimeTrackingResponse> = {};
  // services
  service: PerformanceService;

  constructor(_rootStore: CoreRootStore) {
    makeObservable(this, {
      spotlightMap: observable,
      settingsMap: observable,
      kpiMap: observable,
      pointRuleMap: observable,
      awardImageMap: observable,
      flagMap: observable,
      stateTimerMap: observable,
      issueTimeTrackingMap: observable,
      fetchSpotlight: action,
      fetchSettings: action,
      updateSettings: action,
      fetchKPIs: action,
      createKPI: action,
      updateKPI: action,
      deleteKPI: action,
      createLevel: action,
      updateLevel: action,
      deleteLevel: action,
      createReward: action,
      deleteReward: action,
      fetchPointRules: action,
      createPointRule: action,
      updatePointRule: action,
      deletePointRule: action,
      fetchAwardImages: action,
      uploadAwardImage: action,
      addAwardImageUrl: action,
      updateAwardImage: action,
      deleteAwardImage: action,
      fetchFlags: action,
      updateFlag: action,
      fetchStateTimers: action,
      updateStateTimer: action,
      fetchIssueTimeTracking: action,
      updateIssueTimeTracking: action,
    });
    this.service = new PerformanceService();
  }

  // spotlight
  fetchSpotlight = async (workspaceSlug: string) => {
    const data = await this.service.getEmployeeOfTheMonth(workspaceSlug);
    runInAction(() => {
      this.spotlightMap[workspaceSlug] = data;
    });
    return data;
  };

  // settings
  fetchSettings = async (workspaceSlug: string) => {
    const data = await this.service.getSettings(workspaceSlug);
    runInAction(() => {
      this.settingsMap[workspaceSlug] = data;
    });
    return data;
  };

  updateSettings = async (workspaceSlug: string, payload: Partial<IPerformanceSetting>) => {
    const data = await this.service.updateSettings(workspaceSlug, payload);
    runInAction(() => {
      this.settingsMap[workspaceSlug] = { ...this.settingsMap[workspaceSlug], ...data };
    });
    return data;
  };

  // kpis
  fetchKPIs = async (workspaceSlug: string) => {
    const data = await this.service.listKPIs(workspaceSlug);
    runInAction(() => {
      this.kpiMap[workspaceSlug] = data;
    });
    return data;
  };

  createKPI = async (workspaceSlug: string, payload: Partial<TKPIDefinitionFormData>) => {
    const kpi = await this.service.createKPI(workspaceSlug, payload);
    runInAction(() => {
      this.kpiMap[workspaceSlug] = [...(this.kpiMap[workspaceSlug] ?? []), kpi];
    });
    return kpi;
  };

  updateKPI = async (workspaceSlug: string, kpiId: string, payload: Partial<TKPIDefinitionFormData>) => {
    const kpi = await this.service.updateKPI(workspaceSlug, kpiId, payload);
    runInAction(() => {
      this.kpiMap[workspaceSlug] = (this.kpiMap[workspaceSlug] ?? []).map((item) => (item.id === kpiId ? kpi : item));
    });
    return kpi;
  };

  deleteKPI = async (workspaceSlug: string, kpiId: string) => {
    await this.service.deleteKPI(workspaceSlug, kpiId);
    runInAction(() => {
      this.kpiMap[workspaceSlug] = (this.kpiMap[workspaceSlug] ?? []).filter((item) => item.id !== kpiId);
    });
  };

  createLevel = async (workspaceSlug: string, kpiId: string, payload: Partial<TKPIPerformanceLevelFormData>) => {
    const level = await this.service.createLevel(workspaceSlug, kpiId, payload);
    await this.fetchKPIs(workspaceSlug);
    return level;
  };

  updateLevel = async (
    workspaceSlug: string,
    kpiId: string,
    levelId: string,
    payload: Partial<TKPIPerformanceLevelFormData>
  ) => {
    const level = await this.service.updateLevel(workspaceSlug, kpiId, levelId, payload);
    await this.fetchKPIs(workspaceSlug);
    return level;
  };

  deleteLevel = async (workspaceSlug: string, kpiId: string, levelId: string) => {
    await this.service.deleteLevel(workspaceSlug, kpiId, levelId);
    await this.fetchKPIs(workspaceSlug);
  };

  createReward = async (
    workspaceSlug: string,
    levelId: string,
    payload: { reward_type: TKPIRewardType; reward_value: string }
  ) => {
    await this.service.createReward(workspaceSlug, levelId, payload);
    await this.fetchKPIs(workspaceSlug);
  };

  deleteReward = async (workspaceSlug: string, levelId: string, rewardId: string) => {
    await this.service.deleteReward(workspaceSlug, levelId, rewardId);
    await this.fetchKPIs(workspaceSlug);
  };

  // point rules
  fetchPointRules = async (workspaceSlug: string) => {
    const data = await this.service.listPointRules(workspaceSlug);
    runInAction(() => {
      this.pointRuleMap[workspaceSlug] = data;
    });
    return data;
  };

  createPointRule = async (workspaceSlug: string, payload: Partial<TDeveloperPointRuleFormData>) => {
    const rule = await this.service.createPointRule(workspaceSlug, payload);
    runInAction(() => {
      this.pointRuleMap[workspaceSlug] = [...(this.pointRuleMap[workspaceSlug] ?? []), rule];
    });
    return rule;
  };

  updatePointRule = async (workspaceSlug: string, ruleId: string, payload: Partial<TDeveloperPointRuleFormData>) => {
    const rule = await this.service.updatePointRule(workspaceSlug, ruleId, payload);
    runInAction(() => {
      this.pointRuleMap[workspaceSlug] = (this.pointRuleMap[workspaceSlug] ?? []).map((item) =>
        item.id === ruleId ? rule : item
      );
    });
    return rule;
  };

  deletePointRule = async (workspaceSlug: string, ruleId: string) => {
    await this.service.deletePointRule(workspaceSlug, ruleId);
    runInAction(() => {
      this.pointRuleMap[workspaceSlug] = (this.pointRuleMap[workspaceSlug] ?? []).filter((item) => item.id !== ruleId);
    });
  };

  // award pictures
  fetchAwardImages = async (workspaceSlug: string) => {
    const data = await this.service.listAwardImages(workspaceSlug);
    runInAction(() => {
      this.awardImageMap[workspaceSlug] = data;
    });
    return data;
  };

  private addAwardImage = (workspaceSlug: string, image: IAwardImage) => {
    runInAction(() => {
      this.awardImageMap[workspaceSlug] = [...(this.awardImageMap[workspaceSlug] ?? []), image];
    });
    return image;
  };

  uploadAwardImage = async (workspaceSlug: string, title: string, file: File) =>
    this.addAwardImage(workspaceSlug, await this.service.uploadAwardImage(workspaceSlug, title, file));

  addAwardImageUrl = async (workspaceSlug: string, title: string, imageUrl: string) =>
    this.addAwardImage(workspaceSlug, await this.service.createAwardImageFromUrl(workspaceSlug, title, imageUrl));

  updateAwardImage = async (
    workspaceSlug: string,
    imageId: string,
    payload: Partial<Pick<IAwardImage, "title" | "display_order" | "is_active">>
  ) => {
    const image = await this.service.updateAwardImage(workspaceSlug, imageId, payload);
    runInAction(() => {
      this.awardImageMap[workspaceSlug] = (this.awardImageMap[workspaceSlug] ?? []).map((item) =>
        item.id === imageId ? image : item
      );
    });
    return image;
  };

  deleteAwardImage = async (workspaceSlug: string, imageId: string) => {
    await this.service.deleteAwardImage(workspaceSlug, imageId);
    runInAction(() => {
      this.awardImageMap[workspaceSlug] = (this.awardImageMap[workspaceSlug] ?? []).filter(
        (item) => item.id !== imageId
      );
    });
  };

  // flags
  fetchFlags = async (workspaceSlug: string) => {
    const data = await this.service.listFlags(workspaceSlug);
    runInAction(() => {
      this.flagMap[workspaceSlug] = data;
    });
    return data;
  };

  updateFlag = async (workspaceSlug: string, flagId: string, payload: TFlagUpdate) => {
    const flag = await this.service.updateFlag(workspaceSlug, flagId, payload);
    runInAction(() => {
      this.flagMap[workspaceSlug] = (this.flagMap[workspaceSlug] ?? []).map((item) =>
        item.id === flagId ? flag : item
      );
    });
    return flag;
  };

  // state timers
  fetchStateTimers = async (workspaceSlug: string, projectId: string) => {
    const data = await this.service.getStateTimers(workspaceSlug, projectId);
    runInAction(() => {
      this.stateTimerMap[projectId] = data;
    });
    return data;
  };

  updateStateTimer = async (
    workspaceSlug: string,
    projectId: string,
    stateId: string,
    payload: Partial<Pick<TStateTimerFlag, "is_timer_start" | "is_timer_stop">>
  ) => {
    const data = await this.service.updateStateTimer(workspaceSlug, projectId, stateId, payload);
    runInAction(() => {
      this.stateTimerMap[projectId] = { ...this.stateTimerMap[projectId], states: data.states };
    });
    return data;
  };

  // work item time tracking
  fetchIssueTimeTracking = async (workspaceSlug: string, projectId: string, issueId: string) => {
    const data = await this.service.getIssueTimeTracking(workspaceSlug, projectId, issueId);
    runInAction(() => {
      this.issueTimeTrackingMap[issueId] = data;
    });
    return data;
  };

  updateIssueTimeTracking = async (
    workspaceSlug: string,
    projectId: string,
    issueId: string,
    payload: TTimeOverridePayload
  ) => {
    const data = await this.service.updateIssueTimeTracking(workspaceSlug, projectId, issueId, payload);
    runInAction(() => {
      this.issueTimeTrackingMap[issueId] = data;
    });
    return data;
  };
}
