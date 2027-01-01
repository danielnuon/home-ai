/**
 * @file Read hooks, one per page resource.
 *
 * The first element of every query key is the resource name the server uses in its `changed`
 * events (see `events.ts`), so an event that names "approvals" refetches exactly the queries whose
 * key starts with "approvals". Nothing here polls: data changes arrive as events (spec 7.13).
 */
import { keepPreviousData, useQueries, useQuery } from "@tanstack/react-query";
import { getJson } from "./client";
import type * as T from "./types";

/**
 * Fetches one resource under its query key. With `keep`, switching to a new key keeps showing the
 * last answer until the new one arrives, so the page does not drop to a loading state between
 * two leads or two searches (spec 7.14, continuity).
 */
function useResource<Data>(key: readonly unknown[], path: string, enabled = true, keep = false) {
  return useQuery({
    queryKey: key,
    queryFn: () => getJson<Data>(path),
    enabled,
    placeholderData: keep ? keepPreviousData : undefined,
  });
}

/** Global banners and navigation badges. */
export const usePlatform = () => useResource<T.PlatformState>(["platform"], "/platform");
/** Which pages are built on the installed Brain (decision 222); never changes while it runs. */
export const useBuild = () => useResource<T.BuildStatus>(["build"], "/build");
/**
 * What Wayfinder knows about the page on screen. Asked again at every opening: its counts come from
 * several resources, so no single `changed` event covers them. Only the start of a long address is
 * sent, which is enough to know the page.
 */
export const useGuidePage = (path: string, open: boolean) => {
  const page = path.slice(0, 200);
  return useQuery({
    queryKey: ["guide", page],
    queryFn: () => getJson<T.GuidePage>(`/guide/page?path=${encodeURIComponent(page)}`),
    enabled: open,
    staleTime: 0,
  });
};
/** Platform updates: what is waiting on main and how the last install went (decision 225). */
export const useUpdates = () => useResource<T.UpdatesOverview>(["updates"], "/updates");
/** Everything on Today. */
export const useToday = () => useResource<T.TodayOverview>(["today"], "/today");
/** Approval cards. */
export const useApprovals = () => useResource<T.Approval[]>(["approvals"], "/approvals");
/** Critical decision records. */
export const useDecisions = () => useResource<T.CriticalDecision[]>(["decisions"], "/decisions");
/** Running and queued tasks. */
export const useLiveTasks = () => useResource<T.LiveTask[]>(["live"], "/live");
/** One task's transcript; disabled until a task is chosen. */
export const useTaskDetail = (taskId: string | null) =>
  useResource<T.TaskDetail>(["live", taskId], `/live/${taskId ?? ""}`, taskId !== null);
/** The Work board. */
export const useWorkBoard = () => useResource<T.WorkBoard>(["work"], "/work");
/** One work item's page. */
export const useWorkItem = (itemId: string) =>
  useResource<T.WorkItemDetail>(["work", "item", itemId], `/work-items/${itemId}`);
/** The Directory. */
export const useDirectory = () => useResource<T.Directory>(["directory"], "/directory");
/** Personal cases and domains. */
export const usePersonal = () => useResource<T.PersonalOverview>(["personal"], "/personal");
/** Finance for one principal. */
export const useFinance = (principal: T.Principal) =>
  useResource<T.FinanceOverview>(["finance", principal], `/finance/${principal}`, true, true);
/** One domain's records and documents; under "personal", so the page's events refetch it. */
export const useDomain = (domainId: string) =>
  useResource<T.DomainDetail>(["personal", "domain", domainId], `/domains/${domainId}`);
/** The rows behind one Finance figure; disabled until a figure is chosen. */
export const useFigureSources = (principal: T.Principal, figureId: string | null) =>
  useResource<T.FigureSources>(
    ["finance", principal, "sources", figureId],
    `/finance/${principal}/sources/${figureId ?? ""}`,
    figureId !== null,
  );
/** The months with a recap, as covers. */
export const useFinanceRecaps = (principal: T.Principal) =>
  useResource<T.FinanceRecaps>(["finance", principal, "recaps"], `/finance/${principal}/recaps`);
/** One month's recap. */
export const useFinanceRecap = (principal: T.Principal, month: string) =>
  useResource<T.FinanceRecap>(
    ["finance", principal, "recaps", month],
    `/finance/${principal}/recaps/${month}`,
  );
/** One month's filed report. */
export const useFinanceClose = (principal: T.Principal, month: string) =>
  useResource<T.FinanceClose>(
    ["finance", principal, "closes", month],
    `/finance/${principal}/closes/${month}`,
  );
/**
 * Pictures. The model worker sends no events, so this is the one resource that asks again by itself:
 * every ten seconds while a picture is waiting or being made.
 */
export const useMedia = () =>
  useQuery({
    queryKey: ["media"],
    queryFn: () => getJson<T.MediaPage>("/media"),
    refetchInterval: ({ state }) => (state.data?.queue.length ? 10_000 : false),
  });
/** What the last test run of other models found. */
export const useModelFinder = () => useResource<T.ModelFinder>(["model-finder"], "/model-finder");
/** Whether dictation and reading aloud answer; asked for only where speech is open. */
export const useSpeechOverview = (enabled = true) =>
  useResource<T.SpeechOverview>(["speech"], "/speech", enabled);
/** Contacts and household. */
export const useContacts = () => useResource<T.ContactsOverview>(["contacts"], "/contacts");
/** One contact's sheet: channels, history and what mentions it; off until one is chosen. */
export const useContactDetail = (contactId: string | null) =>
  useResource<T.ContactDetail>(
    ["contacts", contactId],
    `/contacts/${contactId ?? ""}`,
    contactId !== null,
    true,
  );
/** Setup steps. */
export const useSetup = () => useResource<T.SetupStep[]>(["setup"], "/setup");
/** Every setting and the hard limits. */
export const useSettings = () => useResource<T.SettingsIndex>(["settings"], "/settings");
/** System page. */
export const useSystem = () => useResource<T.SystemOverview>(["system"], "/system");
/** Services page. */
export const useServices = () => useResource<T.ServicesOverview>(["services"], "/services");
/** Models page. */
export const useModels = () => useResource<T.ModelsOverview>(["models"], "/models");
/** Spend page. */
export const useSpend = () => useResource<T.SpendOverview>(["spend"], "/spend");
/** Schedule page. */
export const useSchedule = () => useResource<T.ScheduleOverview>(["schedule"], "/schedule");
/** Security page. */
export const useSecurity = () => useResource<T.SecurityOverview>(["security"], "/security");
/** Backups page. */
export const useBackups = () => useResource<T.BackupsOverview>(["backups"], "/backups");
/** Local agents: the local coding agents' task queue, read-only (decision 230). */
export const useLocalQueue = () =>
  useResource<T.LocalQueueOverview>(["local-queue"], "/local-queue");
const localQueueRun = (taskId: string | null, attempt: number) => ({
  queryKey: ["local-queue", "run", taskId, attempt],
  queryFn: () =>
    getJson<T.QueueRun>(`/local-queue/runs/${encodeURIComponent(taskId ?? "")}/${attempt}`),
  enabled: taskId !== null && attempt > 0,
});
/** One job attempt's step timeline (decision 257); refetched with the queue while it runs. */
export const useLocalQueueRun = (taskId: string | null, attempt: number) =>
  useQuery(localQueueRun(taskId, attempt));
/** Several jobs' timelines at once, in the order asked; a null id is not fetched. */
export const useLocalQueueRuns = (jobs: { id: string | null; attempt: number }[]) =>
  useQueries({ queries: jobs.map((job) => localQueueRun(job.id, job.attempt)) });
/** The agents' stated reasons from recent job timelines, newest first (decision 258). */
export const useQueueDecisions = () =>
  useResource<T.QueueDecisions>(["local-queue", "decisions"], "/local-queue/decisions");
/** The idea chats, newest first (spec v2 §14). */
export const useIdeas = () => useResource<T.IdeaList>(["ideas"], "/idea-chats");
/** One idea chat; off for a request that didn't start as an idea. */
export const useIdea = (id: string, enabled: boolean) =>
  useResource<T.IdeaView>(["ideas", id], `/idea-chats/${encodeURIComponent(id)}`, enabled);
/** The requests the queue reports; refetched with the queue, which writes both files. */
export const useRequests = () =>
  useResource<T.RequestList>(["local-queue", "requests"], "/requests");
/** One request with the requirements to approve. */
export const useRequest = (id: string) =>
  useResource<T.RequestView>(
    ["local-queue", "requests", id],
    `/requests/${encodeURIComponent(id)}`,
  );
/** Every persona file, read-only (decision 258). */
export const usePersonas = () => useResource<T.PersonasOverview>(["personas"], "/personas");
/** One persona with its prompt. */
export const usePersona = (id: string) =>
  useResource<T.PersonaDetail>(["personas", id], `/personas/${encodeURIComponent(id)}`);
/** Build progress: tracks the release plan against the live queue (decision 249). */
export const useBuildProgress = () =>
  useResource<T.BuildProgress>(["local-queue", "build-progress"], "/build-progress");
/** Maintenance page. */
export const useMaintenance = () =>
  useResource<T.MaintenanceOverview>(["maintenance"], "/maintenance");
/** Connections page. */
export const useConnections = () =>
  useResource<T.ConnectionsOverview>(["connections"], "/connections");
/** Predicted versus actual for a setting's latest change; refetched with the settings. */
export const useSettingOutcomes = (key: string, enabled: boolean) =>
  useResource<T.SettingOutcomes>(
    ["settings", key, "outcomes"],
    `/settings/${key}/outcomes`,
    enabled,
  );
/** Voice page. */
export const useVoice = () => useResource<T.VoiceOverview>(["voice"], "/voice");
/** Docs page. */
export const useDocs = () => useResource<T.DocsOverview>(["docs"], "/docs");
/** The Memory view: every saved note (spec 15.9.7). */
export const useMemory = () => useResource<T.MemoryOverview>(["memory"], "/memory");
/** Chat with a lead: its threads, and one thread's messages (`null` for a new chat). */
export const useChat = (leadId: string, threadId: string | null) =>
  useResource<T.ChatThread>(
    ["chat", leadId, threadId ?? "new"],
    threadId ? `/chat/${leadId}?thread=${encodeURIComponent(threadId)}` : `/chat/${leadId}`,
    true,
    true,
  );
/** One document in the Docs reader. */
export const useDocPage = (docId: string) =>
  useResource<T.DocPage>(["docs", docId], `/docs/${docId}`);
/** Recently deleted items. */
export const useTrash = () => useResource<T.TrashOverview>(["trash"], "/trash");
/** The offline library's page; off until the feature is on. */
export const useLibrary = (enabled: boolean) =>
  useResource<T.LibraryOverview>(["library"], "/library", enabled);
/** Library search; disabled for empty words. */
export const useLibrarySearch = (query: string) =>
  useResource<T.LibrarySearchResults>(
    ["library", "search", query],
    `/library/search?q=${encodeURIComponent(query)}`,
    query.trim() !== "",
    true,
  );
/** Search results; disabled for an empty query. */
export const useSearch = (query: string) =>
  useResource<T.SearchResults>(
    ["search", query],
    `/search?q=${encodeURIComponent(query)}`,
    query.trim() !== "",
  );
/** A service's full masked log. */
export const useServiceLog = (serviceId: string) =>
  useResource<T.ServiceLog>(["services", serviceId], `/services/${serviceId}/logs`);
/** The metric catalog with 7- and 30-day trends for one page (spec 7.18). */
export const useMetrics = (page: "system" | "models" | "settings") =>
  useResource<T.MetricCatalog>(["metrics", page], `/metrics?page=${page}`);
/** Every area with its rollup counts. */
export const useAreas = () => useResource<T.AreasOverview>(["areas"], "/areas");
/** One area's detail with its rollup lists. */
export const useArea = (slug: string) =>
  useResource<T.AreaDetail>(["areas", slug], `/areas/${encodeURIComponent(slug)}`);
/** One note, read-only. */
export const useNote = (cls: string, rel: string) =>
  useResource<T.NoteView>(
    ["notes", cls, rel],
    `/notes/${cls}/${rel.split("/").map(encodeURIComponent).join("/")}`,
  );
/** The vault section of Today: across every area, at most 20 per list. */
export const useVaultToday = () => useResource<T.VaultToday>(["vault-today"], "/vault-today");
/** The newest quick notes or drafts, at most 30; off while that part of Brain is held. */
export const useVaultRecent = (folder: "captures" | "drafts", enabled: boolean) =>
  useResource<T.RecentNotes>(["vault-recent", folder], `/vault-recent/${folder}`, enabled);
