import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { UserRoundCog } from "lucide-react"
import { useState } from "react"

import { type ItemPublic, ItemsService, UsersService } from "@/client"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { DropdownMenuItem } from "@/components/ui/dropdown-menu"
import { LoadingButton } from "@/components/ui/loading-button"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"

interface TransferItemProps {
  item: ItemPublic
  onSuccess: () => void
}

const TransferItem = ({ item, onSuccess }: TransferItemProps) => {
  const [isOpen, setIsOpen] = useState(false)
  const [newOwnerId, setNewOwnerId] = useState<string>("")
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const { data: users } = useQuery({
    queryKey: ["users", "transfer-targets"],
    queryFn: () => UsersService.readUsers({ skip: 0, limit: 1000 }),
    enabled: isOpen,
  })

  const candidates = (users?.data ?? []).filter(
    (user) => user.is_active && user.id !== item.owner_id,
  )

  const mutation = useMutation({
    mutationFn: () =>
      ItemsService.transferItem({
        id: item.id,
        requestBody: { new_owner_id: newOwnerId },
      }),
    onSuccess: () => {
      showSuccessToast("Item transferred successfully")
      setIsOpen(false)
      setNewOwnerId("")
      onSuccess()
    },
    onError: handleError.bind(showErrorToast),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["items"] })
    },
  })

  return (
    <Dialog open={isOpen} onOpenChange={setIsOpen}>
      <DropdownMenuItem
        onSelect={(e) => e.preventDefault()}
        onClick={() => setIsOpen(true)}
      >
        <UserRoundCog />
        Transfer Item
      </DropdownMenuItem>
      <DialogContent className="sm:max-w-md">
        <form
          onSubmit={(e) => {
            e.preventDefault()
            if (newOwnerId) mutation.mutate()
          }}
        >
          <DialogHeader>
            <DialogTitle>Transfer Item</DialogTitle>
            <DialogDescription>
              Reassign "{item.title}" to another active user.
            </DialogDescription>
          </DialogHeader>
          <div className="py-4">
            <Select value={newOwnerId} onValueChange={setNewOwnerId}>
              <SelectTrigger className="w-full" aria-label="New owner">
                <SelectValue placeholder="Select a user" />
              </SelectTrigger>
              <SelectContent>
                {candidates.map((user) => (
                  <SelectItem key={user.id} value={user.id}>
                    {user.full_name
                      ? `${user.full_name} (${user.email})`
                      : user.email}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <DialogFooter>
            <DialogClose asChild>
              <Button variant="outline" disabled={mutation.isPending}>
                Cancel
              </Button>
            </DialogClose>
            <LoadingButton
              type="submit"
              loading={mutation.isPending}
              disabled={!newOwnerId}
            >
              Transfer
            </LoadingButton>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

export default TransferItem
