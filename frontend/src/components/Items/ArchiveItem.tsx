import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Archive, ArchiveRestore } from "lucide-react"

import { ItemsService } from "@/client"
import { DropdownMenuItem } from "@/components/ui/dropdown-menu"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"

interface ArchiveItemProps {
  id: string
  /** true: archive an active item. false: restore an archived one. */
  archive: boolean
  onSuccess: () => void
}

const ArchiveItem = ({ id, archive, onSuccess }: ArchiveItemProps) => {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const mutation = useMutation({
    mutationFn: () =>
      archive
        ? ItemsService.archiveItem({ id })
        : ItemsService.restoreItem({ id }),
    onSuccess: () => {
      showSuccessToast(
        archive
          ? "Item archived. You can restore it from the Archived tab."
          : "Item restored",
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
      onSelect={(e) => e.preventDefault()}
      onClick={() => mutation.mutate()}
    >
      {archive ? <Archive /> : <ArchiveRestore />}
      {archive ? "Archive Item" : "Restore Item"}
    </DropdownMenuItem>
  )
}

export default ArchiveItem
