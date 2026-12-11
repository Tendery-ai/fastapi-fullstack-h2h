import { EllipsisVertical } from "lucide-react"
import { useState } from "react"

import type { ItemPublic } from "@/client"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import useAuth from "@/hooks/useAuth"
import ArchiveItem from "../Items/ArchiveItem"
import DeleteItem from "../Items/DeleteItem"
import EditItem from "../Items/EditItem"
import RestoreItem from "../Items/RestoreItem"
import TransferItem from "../Items/TransferItem"

interface ItemActionsMenuProps {
  item: ItemPublic
}

export const ItemActionsMenu = ({ item }: ItemActionsMenuProps) => {
  const [open, setOpen] = useState(false)
  const { user } = useAuth()
  const close = () => setOpen(false)

  return (
    <DropdownMenu open={open} onOpenChange={setOpen}>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon">
          <EllipsisVertical />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        {item.is_archived ? (
          <RestoreItem id={item.id} onSuccess={close} />
        ) : (
          <>
            <EditItem item={item} onSuccess={close} />
            <ArchiveItem id={item.id} onSuccess={close} />
          </>
        )}
        {user?.is_superuser && <TransferItem item={item} onSuccess={close} />}
        <DeleteItem id={item.id} onSuccess={close} />
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
