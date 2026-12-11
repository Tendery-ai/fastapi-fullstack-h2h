import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Archive, ArchiveRestore } from "lucide-react"

import { type ItemPublic, ItemsService } from "@/client"
import { DropdownMenuItem } from "@/components/ui/dropdown-menu"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"

interface ArchiveItemProps {
  item: ItemPublic
  onSuccess: () => void
}

const ArchiveItem = ({ item, onSuccess }: ArchiveItemProps) => {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const isArchived = Boolean(item.archived_at)

  const mutation = useMutation({
    mutationFn: () =>
      isArchived
        ? ItemsService.restoreItem({ id: item.id })
        : ItemsService.archiveItem({ id: item.id }),
    onSuccess: () => {
      showSuccessToast(
        isArchived
          ? "Item restored successfully"
          : "Item archived successfully",
      )
      onSuccess()
    },
    onError: handleError.bind(showErrorToast),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["items"] })
    },
  })

  return (
    <DropdownMenuItem
      disabled={mutation.isPending}
      onSelect={(e) => {
        e.preventDefault()
        mutation.mutate()
      }}
    >
      {isArchived ? <ArchiveRestore /> : <Archive />}
      {isArchived ? "Restore Item" : "Archive Item"}
    </DropdownMenuItem>
  )
}

export default ArchiveItem
