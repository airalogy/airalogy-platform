# Funding and expenses

An organization administrator can enable Funding and expenses in organization settings. The organization owner assigns reviewers and finance staff. In a single-organization workspace, members can then open More → Funding and expenses. Members can read their own claims. Reviewers and finance staff can read organization claims and evidence. Only finance staff can prepare payments, record accounting vouchers and export the reconciliation package. Another person must review the applicant's claim.

## Check the organization’s funds

Open Funding and expenses → Organization funds. Owners and finance staff have access by default. In organization settings, the owner can grant a member separate access to totals or revoke it. Fund managers retain access to their assigned funds. A member who receives only overview access can still track their own claims. Access to other members’ documents, bank actions and reconciliation exports requires the relevant finance role.

Finance staff record the reconciled closing balance of all CNY accounts and the statement date. Until then, only approved unpaid expenses have a value. Estimated cash equals the closing balance plus later fund receipts recorded here, less later confirmed payments and current outstanding approved expenses. Payments in progress remain outstanding. The closing balance includes all movements on its date. Other cash movements are reflected at the next reconciliation. Restricted funding remains subject to its terms.

## Submit and review a claim

Choose employee reimbursement or supplier payment. Enter each expense date, description and amount, then attach the invoices or supporting evidence. Leave shared costs at organization level or allocate lines to projects and funding sources. Split one invoice across lines within a claim and attach it once. The workspace checks invoice numbers and identical files against other active claims.

The applicant can withdraw a claim before finance verification. A business reviewer approves the purpose, then a finance reviewer confirms or reduces each amount. Rejections retain a reason and the applicant can submit a corrected claim.

## Pay and reconcile

In Payments, choose the payee and select the amounts to transfer. A transfer can cover several claims for one payee or part of a single expense. Preparing a payment reserves those lines while the cashier uses the bank. After bank confirmation, enter the actual date and transaction reference. A failed or canceled payment releases the reservation. A successful partial payment leaves the outstanding amount in the queue.

Enter the accounting date and voucher once the accountant has booked the expense. Booking may precede payment. A fully paid and booked claim can be archived. An authorized project book shows the verified project cost and the confirmed cash outflow on their respective dates.

## Track funding and export records

Finance staff can register a funding source, budget, manager, deadline and individual receipts. The designated manager can see that fund's balances. Uncommitted budget subtracts all approved expenses from the budget. Uncommitted cash subtracts those expenses from recorded receipts.

Finance staff can download a ZIP containing claim lines, payment allocations, original attachments and a machine-readable JSON manifest. Both CSVs use integer CNY fen. The export includes bank references and accounting vouchers for reconciliation.

An external accountant can fill in the booking date (YYYY-MM-DD) and voucher for each claim in `bookings.csv` and return the UTF-8 CSV. Finance can import it from Payments. Blank rows are skipped, matching bookings can be imported again, and a conflicting entry rejects the batch. This import changes only accounting information.
