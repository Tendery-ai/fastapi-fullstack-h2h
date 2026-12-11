import { useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { Archive, Search } from "lucide-react"
import { Suspense, useState } from "react"

import { ItemsService } from "@/client"
import { DataTable } from "@/components/Common/DataTable"
import AddItem from "@/components/Items/AddItem"
import { columns } from "@/components/Items/columns"
import PendingItems from "@/components/Pending/PendingItems"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"

type ItemsView = "active" | "archived"

function getItemsQueryOptions(view: ItemsView) {
  return {
    queryFn: () =>
      ItemsService.readItems({
        skip: 0,
        limit: 100,
        archived: view === "archived",
      }),
    queryKey: ["items", view],
  }
}

export const Route = createFileRoute("/_layout/items")({
  component: Items,
  head: () => ({
    meta: [
      {
        title: "Items - FastAPI Template",
      },
    ],
  }),
})

function ItemsTableContent({ view }: { view: ItemsView }) {
  const { data: items } = useSuspenseQuery(getItemsQueryOptions(view))

  if (items.data.length === 0) {
    const Icon = view === "archived" ? Archive : Search
    return (
      <div className="flex flex-col items-center justify-center text-center py-12">
        <div className="rounded-full bg-muted p-4 mb-4">
          <Icon className="h-8 w-8 text-muted-foreground" />
        </div>
        {view === "archived" ? (
          <>
            <h3 className="text-lg font-semibold">No archived items</h3>
            <p className="text-muted-foreground">
              Items you archive show up here, ready to restore
            </p>
          </>
        ) : (
          <>
            <h3 className="text-lg font-semibold">
              You don't have any items yet
            </h3>
            <p className="text-muted-foreground">
              Add a new item to get started
            </p>
          </>
        )}
      </div>
    )
  }

  return <DataTable columns={columns} data={items.data} />
}

function ItemsTable({ view }: { view: ItemsView }) {
  return (
    <Suspense fallback={<PendingItems />}>
      <ItemsTableContent view={view} />
    </Suspense>
  )
}

function Items() {
  const [view, setView] = useState<ItemsView>("active")

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Items</h1>
          <p className="text-muted-foreground">Create and manage your items</p>
        </div>
        <AddItem />
      </div>
      <Tabs value={view} onValueChange={(v) => setView(v as ItemsView)}>
        <TabsList>
          <TabsTrigger value="active">Active</TabsTrigger>
          <TabsTrigger value="archived">Archived</TabsTrigger>
        </TabsList>
      </Tabs>
      <ItemsTable view={view} />
    </div>
  )
}
