import { EllipsisVertical } from "lucide-react"
import { useState } from "react"

import type { ItemPublic } from "@/client"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import useAuth from "@/hooks/useAuth"
import ArchiveItem from "../Items/ArchiveItem"
import DeleteItem from "../Items/DeleteItem"
import EditItem from "../Items/EditItem"
import TransferItem from "../Items/TransferItem"

interface ItemActionsMenuProps {
  item: ItemPublic
}

export const ItemActionsMenu = ({ item }: ItemActionsMenuProps) => {
  const [open, setOpen] = useState(false)
  const { user } = useAuth()
  const close = () => setOpen(false)
  const isArchived = item.archived_at != null

  return (
    <DropdownMenu open={open} onOpenChange={setOpen}>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon">
          <EllipsisVertical />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        {isArchived ? (
          <>
            <ArchiveItem id={item.id} archive={false} onSuccess={close} />
            {user?.is_superuser && (
              <TransferItem item={item} onSuccess={close} />
            )}
            <DropdownMenuSeparator />
            <DeleteItem id={item.id} onSuccess={close} />
          </>
        ) : (
          <>
            <EditItem item={item} onSuccess={close} />
            {user?.is_superuser && (
              <TransferItem item={item} onSuccess={close} />
            )}
            <ArchiveItem id={item.id} archive onSuccess={close} />
          </>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
