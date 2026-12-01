---
title: "ui-core — component catalogue"
status: current
version: "2.0"
audience: frontend, agents
last_reviewed: 2026-11-05
---

# `@djangocfg/ui-core` — components

Every component export, by group. **Scan this before writing a `<div>`.** Import
rules are in [overview.md](overview.md); import everything below from
`@djangocfg/ui-core` directly — the group is where the source lives, not a path.

## Choosing between near-identical exports

The catalogue answers "does it exist". This answers "which one", where the names
alone do not.

| Reaching for | Use | Not |
|---|---|---|
| A date input in a form | `DateField` / `TimeField` / `DateTimeField` (`forms/datetime-field`) | `DatePicker`, `Calendar` — the calendar is the popup surface, not the field |
| An amount of money | `MoneyField` — carries **integer minor units**, never a float | `Input type="number"` |
| A dropdown with search | `Combobox`; `ComboboxAsync` when options are fetched | `Select`, which is a fixed list |
| Multi-select | `MultiSelect` for a short list; `MultiSelectPro` for tags/grouping; `…ProAsync` when fetched | — |
| A side panel | `ResponsiveSheet` — a sheet on desktop, a drawer on mobile | `Sheet` or `Drawer` directly, unless the breakpoint behaviour is deliberate |
| A modal that asks a yes/no | `AlertDialog`, or the imperative `dialog-service` `confirm()` | `Dialog` with hand-built buttons |
| A hint on a button or icon button | `<Button tooltip="Name">` or `tooltip={{ content, hotkey: 'mod+j', side }}`; `TooltipHint` around a non-button | `Tooltip` + `TooltipTrigger` + `TooltipContent` wrapped by hand |
| An empty state | `Empty` + `EmptyTitle` / `EmptyDescription` / `EmptyMedia` | a bespoke centred `<div>` |
| A row in a list with actions | `Item` + `ItemContent` / `ItemActions` / `ItemMedia` | a bespoke flex row |
| A metric readout | `Stat` + `StatValue` / `StatLabel` / `StatTrend` | a bespoke figure |
| A labelled form row | `Field` + `FieldLabel` / `FieldError` / `FieldDescription` | a hand-built `<label>` pair |
| A settings toggle row | `SettingRow` inside `SettingsBlock` | a bespoke flex row |
| A filter control in a toolbar | `FilterButton` inside `FilterBar` | a `Button` restyled to a pill — the row, not the button, owns the height |
| A filter that picks from a list | `FilterMenu` — the pill plus its dropdown; a search field appears on its own past 10 options, and `children` replaces the list with any body (a range slider, a date pair) | a `Popover` wrapped round a `Combobox`, which lands at a different height than its neighbours |
| A segmented switch (All / New / Used) | `TabsList variant="pill"` — capsule, indicator slides between tabs; `size="auto"` shrinks on a phone, `fullWidth="mobile"` spans there only | a hand-built `role="tablist"`, which loses Radix's keyboard handling |

`Container` and `Grid` do **not** exist — use `Stack` or Tailwind utilities.
`Marquee` is in [`@djangocfg/widget-visual`](widgets.md), not here.

## Traps

- **Compound components are not optional.** `Table`, `Card`, `Stat`, `Item`,
  `Empty`, `Field`, `Stepper` and the menus all expose a root plus parts. The
  root alone usually renders nothing useful.
- **`Link` routes through the adapter.** It needs the Next adapter mounted (see
  [layouts](layouts.md)); without it, it falls back to the History API and the
  App Router never sees the navigation.
- **`FilterButton` needs its `FilterBar`.** The row supplies the shared height
  (`--filter-control-h`) and the container query that collapses labels when the
  ROW is tight rather than when the window is. Outside one the pill still
  renders, at a default height and never collapsing.
- **A tooltip is a prop (2026-11-06).** `Button` / `ButtonLink` take `tooltip` (text or `TooltipConfig`); it is drawn only where the device can hover (`useCanHover`), mounts no provider (`UiProviders` does), closes when the pointer leaves, and is a `span`-wrapped hover target on a disabled button. The wrapper form is for non-buttons only. `Button` pins inner `svg` to 16px: a larger icon needs `[&_svg]:size-N` on the button.
- **A `*Variants` export is a class-generator, not a component** —
  `buttonVariants`, `badgeVariants`, `statusVariants` return class strings for
  composing onto another element.

The table below is generated from the upstream barrels and lags a release
behind: `FilterBar`, `FilterButton` and `FilterMenu` (added 2026-09-16) are
not in it yet.

<!-- GENERATED:start -->
_462 exports in 11 groups. Generated from `ui-core/src/components/index.ts` — do not hand-edit._

| Group | Exports | Names |
|---|---|---|
| `boundary` | 2 | `Boundary` · `useBoundary` |
| `data` | 52 | `Avatar` · `AvatarFallback` · `AvatarGroup` · `AvatarImage` · `Badge` · `BadgeOverflow` · `BalancedText` · `Calendar` · `CalendarDayButton` · `Carousel` · `CarouselContent` · `CarouselItem` · `CarouselNext` · `CarouselPrevious` · `CircularProgress` · `CircularProgressCombined` · `CircularProgressIndicator` · `CircularProgressRange` · `CircularProgressTrack` · `CircularProgressValueText` · `DEFAULT_BALANCED_FONT` · `DEFAULT_BALANCED_MAX_WIDTH` · `DatePicker` · `DateRangePicker` · `Progress` · `RelativeTimeCard` · `Stat` · `StatDescription` · `StatIndicator` · `StatLabel` · `StatSeparator` · `StatTrend` · `StatValue` · `Status` · `StatusIndicator` · `StatusLabel` · `Table` · `TableBody` · `TableCaption` · `TableCell` · `TableFooter` · `TableHead` · `TableHeader` · `TableRow` · `Toggle` · `ToggleGroup` · `ToggleGroupItem` · `badgeVariants` · `relativeTimeCardVariants` · `statIndicatorVariants` · `statusVariants` · `toggleVariants` |
| `effects` | 5 | `GlowBackground` · `Swap` · `SwapOff` · `SwapOn` · `useSwap` |
| `feedback` | 23 | `Alert` · `AlertDescription` · `AlertTitle` · `Banner` · `BannerActions` · `BannerClose` · `BannerContent` · `BannerDescription` · `BannerIcon` · `BannerTitle` · `Banners` · `Empty` · `EmptyContent` · `EmptyDescription` · `EmptyHeader` · `EmptyMedia` · `EmptyTitle` · `Preloader` · `PreloaderSkeleton` · `Spinner` · `Toaster` · `useBanner` · `useBanners` |
| `forms` | 86 | `Button` · `ButtonGroup` · `ButtonGroupComponent` · `ButtonGroupSeparator` · `ButtonGroupText` · `ButtonLink` · `CONTROL_SIZE` · `Checkbox` · `CheckboxGroup` · `CheckboxGroupDescription` · `CheckboxGroupItem` · `CheckboxGroupLabel` · `CheckboxGroupList` · `CheckboxGroupMessage` · `DateField` · `DateTimeField` · `DownloadButton` · `Editable` · `EditableInput` · `EditablePreview` · `EditableTextarea` · `Field` · `FieldContent` · `FieldDescription` · `FieldError` · `FieldGroup` · `FieldLabel` · `FieldLegend` · `FieldSeparator` · `FieldSet` · `FieldTitle` · `FilterButton` · `FilterMenu` · `Form` · `FormControl` · `FormDescription` · `FormField` · `FormItem` · `FormLabel` · `FormMessage` · `Input` · `InputAffix` · `InputGroup` · `InputGroupAddon` · `InputGroupButton` · `InputGroupInput` · `InputGroupText` · `InputGroupTextarea` · `InputOTP` · `InputOTPGroup` · `InputOTPSeparator` · `InputOTPSlot` · `Label` · `MaskInput` · `MoneyField` · `NATIVE_FIELD_INPUT_CLASS` · `NativeFieldShell` · `OTPInput` · `PhoneInput` · `PopoverActionButton` · `RadioGroup` · `RadioGroupItem` · `SegmentedInput` · `SettingRow` · `SettingsBlock` · `Slider` · `Switch` · `TagsInput` · `TagsInputInput` · `TagsInputItem` · `TagsInputItemDelete` · `TagsInputItemText` · `Textarea` · `TimeField` · `TimePicker` · `buttonGroupVariants` · `buttonVariants` · `currencyFractionDigits` · `formatDateString` · `joinDateTime` · `minorUnitFactor` · `parseDateString` · `parseDateTimeString` · `splitDateTime` · `useFormField` · `useSmartOTP` |
| `layout` | 30 | `AspectRatio` · `Card` · `CardContent` · `CardDescription` · `CardFooter` · `CardHeader` · `CardTitle` · `FilterBar` · `KeyValue` · `KeyValueAdd` · `KeyValueError` · `KeyValueItem` · `KeyValueKeyInput` · `KeyValueList` · `KeyValueRemove` · `KeyValueValueInput` · `ResizableHandle` · `ResizablePanel` · `ResizablePanelGroup` · `ScrollArea` · `ScrollBar` · `Section` · `SectionHeader` · `Separator` · `Skeleton` · `Stack` · `StackItem` · `Sticky` · `useKeyValueStore` · `useResizableDragging` |
| `navigation` | 140 | `Accordion` · `AccordionContent` · `AccordionItem` · `AccordionTrigger` · `Breadcrumb` · `BreadcrumbEllipsis` · `BreadcrumbItem` · `BreadcrumbLink` · `BreadcrumbList` · `BreadcrumbNavigation` · `BreadcrumbPage` · `BreadcrumbSeparator` · `Collapsible` · `CollapsibleContent` · `CollapsibleTrigger` · `Command` · `CommandDialog` · `CommandEmpty` · `CommandGroup` · `CommandInput` · `CommandItem` · `CommandList` · `CommandSeparator` · `CommandShortcut` · `ContextMenu` · `ContextMenuCheckboxItem` · `ContextMenuContent` · `ContextMenuItem` · `ContextMenuLabel` · `ContextMenuRadioGroup` · `ContextMenuRadioItem` · `ContextMenuSeparator` · `ContextMenuShortcut` · `ContextMenuSub` · `ContextMenuSubContent` · `ContextMenuSubTrigger` · `ContextMenuTrigger` · `Disclosure` · `DropdownMenu` · `DropdownMenuCheckboxItem` · `DropdownMenuContent` · `DropdownMenuGroup` · `DropdownMenuItem` · `DropdownMenuLabel` · `DropdownMenuPortal` · `DropdownMenuRadioGroup` · `DropdownMenuRadioItem` · `DropdownMenuSeparator` · `DropdownMenuShortcut` · `DropdownMenuSub` · `DropdownMenuSubContent` · `DropdownMenuSubTrigger` · `DropdownMenuTrigger` · `Link` · `LinkComponentContext` · `LinkProvider` · `MenuBuilder` · `Menubar` · `MenubarCheckboxItem` · `MenubarContent` · `MenubarGroup` · `MenubarItem` · `MenubarLabel` · `MenubarMenu` · `MenubarPortal` · `MenubarRadioGroup` · `MenubarRadioItem` · `MenubarSeparator` · `MenubarShortcut` · `MenubarSub` · `MenubarSubContent` · `MenubarSubTrigger` · `MenubarTrigger` · `NavigationMenu` · `NavigationMenuContent` · `NavigationMenuIndicator` · `NavigationMenuItem` · `NavigationMenuLink` · `NavigationMenuList` · `NavigationMenuTrigger` · `NavigationMenuViewport` · `Pagination` · `PaginationContent` · `PaginationEllipsis` · `PaginationItem` · `PaginationLink` · `PaginationNext` · `PaginationPrevious` · `PopoverRowButton` · `SIDEBAR_KEYBOARD_SHORTCUT` · `SSRPagination` · `Sidebar` · `SidebarContent` · `SidebarFooter` · `SidebarGroup` · `SidebarGroupAction` · `SidebarGroupContent` · `SidebarGroupLabel` · `SidebarHeader` · `SidebarInput` · `SidebarInset` · `SidebarMenu` · `SidebarMenuAction` · `SidebarMenuBadge` · `SidebarMenuButton` · `SidebarMenuItem` · `SidebarMenuSkeleton` · `SidebarMenuSub` · `SidebarMenuSubButton` · `SidebarMenuSubItem` · `SidebarProvider` · `SidebarRail` · `SidebarSeparator` · `SidebarTrigger` · `StaticPagination` · `Stepper` · `StepperContent` · `StepperDescription` · `StepperIndicator` · `StepperItem` · `StepperList` · `StepperNext` · `StepperPrev` · `StepperSeparator` · `StepperTitle` · `StepperTrigger` · `Tabs` · `TabsContent` · `TabsList` · `TabsTrigger` · `navigationMenuTriggerStyle` · `revealOnRowInteraction` · `useAccordionMultipleState` · `useAccordionSingleState` · `useDRFPagination` · `useDRFPaginationInfo` · `useLinkComponent` · `useSidebar` · `useStepper` · `useTabsState` |
| `overlay` | 69 | `AlertDialog` · `AlertDialogAction` · `AlertDialogCancel` · `AlertDialogContent` · `AlertDialogDescription` · `AlertDialogFooter` · `AlertDialogHeader` · `AlertDialogOverlay` · `AlertDialogPortal` · `AlertDialogTitle` · `AlertDialogTrigger` · `Dialog` · `DialogClose` · `DialogContent` · `DialogDescription` · `DialogFooter` · `DialogHeader` · `DialogOverlay` · `DialogPortal` · `DialogTitle` · `DialogTrigger` · `Drawer` · `DrawerClose` · `DrawerContent` · `DrawerDescription` · `DrawerFooter` · `DrawerHeader` · `DrawerOverlay` · `DrawerPortal` · `DrawerTitle` · `DrawerTrigger` · `HoverCard` · `HoverCardContent` · `HoverCardTrigger` · `Popover` · `PopoverAnchor` · `PopoverArrow` · `PopoverContent` · `PopoverTrigger` · `ResponsiveSheet` · `ResponsiveSheetContent` · `ResponsiveSheetDescription` · `ResponsiveSheetFooter` · `ResponsiveSheetHeader` · `ResponsiveSheetTitle` · `Sheet` · `SheetClose` · `SheetContent` · `SheetDescription` · `SheetFooter` · `SheetHeader` · `SheetOverlay` · `SheetPortal` · `SheetTitle` · `SheetTrigger` · `SidePanel` · `SidePanelBody` · `SidePanelClose` · `SidePanelContent` · `SidePanelDescription` · `SidePanelFooter` · `SidePanelHeader` · `SidePanelTitle` · `Tooltip` · `TooltipContent` · `TooltipHint` · `TooltipProvider` · `TooltipTrigger` · `useDrawerSize` |
| `primitives` | 3 | `TouchSafeInput` · `TouchSafeSelect` · `TouchSafeTextarea` |
| `select` | 22 | `Combobox` · `ComboboxAsync` · `CountrySelect` · `LanguageSelect` · `MultiSelect` · `MultiSelectPro` · `MultiSelectProAsync` · `Select` · `SelectContent` · `SelectGroup` · `SelectItem` · `SelectLabel` · `SelectScrollDownButton` · `SelectScrollUpButton` · `SelectSeparator` · `SelectTrigger` · `SelectValue` · `TimezoneSelect` · `createOption` · `createOptions` · `detectTimezone` · `timezoneOffsetLabel` |
| `specialized` | 30 | `CopyButton` · `CopyField` · `FLAG_LOADERS` · `Flag` · `ImageWithFallback` · `Item` · `ItemActions` · `ItemContent` · `ItemDescription` · `ItemFooter` · `ItemGroup` · `ItemHeader` · `ItemMedia` · `ItemSeparator` · `ItemTitle` · `Kbd` · `KbdGroup` · `LANGUAGE_TO_COUNTRY` · `LanguageFlag` · `Portal` · `Presence` · `Primitive` · `TokenIcon` · `VisuallyHidden` · `VisuallyHiddenInput` · `dispatchDiscreteCustomEvent` · `getAllTokenSymbols` · `getLanguageCountryCode` · `getTokensByCategory` · `searchTokens` |
<!-- GENERATED:end -->

## Where to look next

The prop contract is the source. In the djangocfg checkout:
`projects/solution/frontend/packages/ui-core/src/components/<group>/<name>/`.
Several carry their own README — `forms/datetime-field/`, `forms/money-field/`,
`select/`, `boundary/`.

Every group also ships `Gallery.stories.tsx`; Storybook (port **6017** in the
djangocfg repo) renders them.
