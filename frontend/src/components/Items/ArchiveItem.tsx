import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Archive } from "lucide-react"

import { ItemsService } from "@/client"
import { DropdownMenuItem } from "@/components/ui/dropdown-menu"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"

interface ArchiveItemProps {
  id: string
  onSuccess: () => void
}

const ArchiveItem = ({ id, onSuccess }: ArchiveItemProps) => {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const mutation = useMutation({
    mutationFn: () => ItemsService.archiveItem({ id }),
    onSuccess: () => {
      showSuccessToast("Item archived successfully")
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
      <Archive />
      Archive Item
    </DropdownMenuItem>
  )
}

export default ArchiveItem
