---
title: "ui-core — hook catalogue"
status: current
version: "2.0"
audience: frontend, agents
last_reviewed: 2026-11-05
---

# `@djangocfg/ui-core` — hooks

Every hook, by topic. Import from `@djangocfg/ui-core` (or
`@djangocfg/ui-core/hooks`; do not mix both in one file).

## The ones worth knowing before you write your own

| Need | Hook |
|---|---|
| Is this a small viewport | `useIsMobile` (<768px), `useIsPhone`, `useIsTabletOrBelow`, or `useMediaQuery` |
| Is this a touch device | `useIsTouch` — **not** the same question as mobile |
| Can the primary input hover (mouse, trackpad) | `useCanHover` — `(hover: hover) and (pointer: fine)`; it gates the `tooltip` prop of `Button` |
| Read/write a query param as state | `useQueryState` (`shallow: true` for a pure view toggle), or `useQueryParams` for several |
| Navigate | `useNavigate` / `useRouter` / `useLocation` — router-adapter aware |
| Countdown to a deadline | `useCountdown` / `useCountdownFromSeconds` |
| Silence the loading bar or the scroll-to-top on one page | `useNavigationBehavior({ progress: false, scroll: false })` (lives in `@djangocfg/ui-core/route-progress`, re-exported from the root) |
| Is this nav item current | `useIsActive` |
| Back, but not off-site | `useBackOrFallback` |
| Persist a value | `useLocalStorage` / `useSessionStorage` / `useStoredValue` |
| Debounce | `useDebounce` (value) or `useDebouncedCallback` (function) |
| Copy to clipboard | `useCopy` — **not** `useClipboard`, which does not exist |
| Element size | `useSize` / `useResizeObserver` |
| Lock body scroll behind an overlay | `useBodyScrollLock` |
| Toast | `useToast` |
| Is this browser tab active / the leader | `useIsTabActive` / `useIsTabLeader` |
| Keyboard shortcut | `useHotkey`, `useHotkeyChord`, `useHotkeyHelp` |
| Resolved light/dark | `useResolvedTheme` |

## Traps

- **`useResizeObserver` + a synchronous `scrollTop` write corrupts a virtualised
  list.** Never write `scrollTop` synchronously inside a ResizeObserver callback
  over `react-virtuoso`: it corrupts the size cache and the transcript renders
  blank with duplicate `data-index` rows.
- **There is no `useTheme`.** Read `useResolvedTheme`, or the theme provider from
  [`@djangocfg/layouts`](layouts.md).
- **A query write is a navigation unless it is shallow.** `useQueryState`
  `setValue` goes through the router, so on a `force-dynamic` Next page it
  re-fetches the RSC payload. For a view toggle (tab, sort, filter panel) pass
  `shallow: true` (hook option; a call option wins, then the hook, then
  `false`): it rewrites the URL with `history.replaceState`/`pushState(null, …)`,
  makes no request, shows no bar, keeps the scroll, and Back/Forward still work.
  The history state must stay `null`: Next only syncs `useSearchParams` for
  entries without its own keys.
- **The loading bar is not a hook concern.** It is `BaseApp`'s
  `progressBar` option; hooks only opt out of it per call (`progress: false`).
- **Router hooks need the adapter.** Without the Next adapter mounted they fall
  back to the History API and the App Router never sees the navigation.

<!-- GENERATED:start -->
_70 hooks in 14 topics. Generated from `ui-core/src/hooks/` — do not hand-edit._

| Topic | Exports | Names |
|---|---|---|
| `audio` | 3 | `useAudioPrefs` · `useNotificationSounds` · `useSoundEffect` |
| `debug` | 1 | `useDebugTools` |
| `device` | 5 | `useBrowserDetect` · `useBrowserLanguages` · `useDeviceDetect` · `useShortcutModLabel` · `useTouchSafeStyle` |
| `dom` | 13 | `useBodyScrollLock` · `useCopy` · `useFormReset` · `useHighlight` · `useImageLoader` · `useIsScrolling` · `useLayoutEffect` · `useResizeObserver` · `useScroll` · `useScrollDirection` · `useScrollPosition` · `useScrollSpy` · `useSize` |
| `events` | 1 | `useEventListener` |
| `feedback` | 1 | `useToast` |
| `hotkey` | 5 | `useHotkey` · `useHotkeyChord` · `useHotkeyHelp` · `useHotkeysContext` · `useRegisterHotkey` |
| `media` | 9 | `useBlockGestureZoom` · `useCanHover` · `useDisplayMode` · `useIsMobile` · `useIsPhone` · `useIsPwa` · `useIsTabletOrBelow` · `useIsTouch` · `useMediaQuery` |
| `router` | 15 | `useBackOrFallback` · `useHashState` · `useIsActive` · `useLocation` · `useLocationProperty` · `useNavigate` · `useNavigationBehavior` · `usePathnameChange` · `useQueryParams` · `useQueryState` · `useRouter` · `useRouterAdapter` · `useScrollToTop` · `useSmartLink` · `useUrlBuilder` |
| `state` | 5 | `useCallbackRef` · `useDebounce` · `useDebouncedCallback` · `usePrevious` · `useStateMachine` |
| `storage` | 5 | `useLocalStorage` · `useResolvedStorageKey` · `useSessionStorage` · `useStorageNamespace` · `useStoredValue` |
| `tabs` | 4 | `useActiveTab` · `useActiveTabStore` · `useIsTabActive` · `useIsTabLeader` |
| `theme` | 1 | `useResolvedTheme` |
| `time` | 2 | `useCountdown` · `useCountdownFromSeconds` |
<!-- GENERATED:end -->

## Where to look next

`packages/ui-core/src/hooks/<topic>/<name>.ts` in the djangocfg checkout.
