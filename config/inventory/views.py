import csv
from django.http import HttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from .models import Medicine, StockTransfer
from suppliers.models import Supplier
from accounts.models import Branch


def is_admin(user):
    return user.is_superuser or (hasattr(user, 'profile') and user.profile.role == 'ADMIN')


@login_required
def medicine_list(request):
    query = request.GET.get('q', '').strip()
    branch_id = request.GET.get('branch_id', '').strip()

    medicines = Medicine.objects.select_related('supplier', 'branch').all().order_by('name')

    if branch_id:
        medicines = medicines.filter(branch_id=branch_id)
    elif not is_admin(request.user) and hasattr(request.user, 'profile') and request.user.profile.branch:
        medicines = medicines.filter(branch=request.user.profile.branch)

    if query:
        medicines = medicines.filter(
            Q(name__icontains=query) |
            Q(generic_name__icontains=query) |
            Q(barcode__icontains=query) |
            Q(batch_no__icontains=query)
        )

    branches = Branch.objects.all()
    return render(request, 'inventory/medicine_list.html', {
        'medicines': medicines,
        'branches': branches,
        'query': query,
    })


@login_required
def medicine_create(request):
    if not is_admin(request.user):
        messages.error(request, 'Only Admin can add new medicines.')
        return redirect('medicine_list')

    suppliers = Supplier.objects.all()
    branches = Branch.objects.all()

    if request.method == 'POST':
        branch_id = request.POST.get('branch') or None
        supplier_id = request.POST.get('supplier') or None

        Medicine.objects.create(
            branch=Branch.objects.filter(id=branch_id).first() if branch_id else None,
            supplier=Supplier.objects.filter(id=supplier_id).first() if supplier_id else None,
            name=request.POST.get('name'),
            generic_name=request.POST.get('generic_name'),
            batch_no=request.POST.get('batch_no', ''),
            barcode=request.POST.get('barcode', ''),
            purchase_price=request.POST.get('purchase_price'),
            selling_price=request.POST.get('selling_price'),
            stock_quantity=request.POST.get('stock_quantity', 0),
            damaged_quantity=request.POST.get('damaged_quantity', 0),
            expiry_date=request.POST.get('expiry_date'),
        )
        messages.success(request, 'Medicine added successfully!')
        return redirect('medicine_list')

    return render(request, 'inventory/medicine_form.html', {
        'suppliers': suppliers,
        'branches': branches,
        'title': 'Add New Medicine'
    })


@login_required
def medicine_update(request, pk):
    if not is_admin(request.user):
        messages.error(request, 'Only Admin can edit medicines.')
        return redirect('medicine_list')

    medicine = get_object_or_404(Medicine, pk=pk)
    suppliers = Supplier.objects.all()
    branches = Branch.objects.all()

    if request.method == 'POST':
        branch_id = request.POST.get('branch') or None
        supplier_id = request.POST.get('supplier') or None

        medicine.branch = Branch.objects.filter(id=branch_id).first() if branch_id else None
        medicine.supplier = Supplier.objects.filter(id=supplier_id).first() if supplier_id else None
        medicine.name = request.POST.get('name')
        medicine.generic_name = request.POST.get('generic_name')
        medicine.batch_no = request.POST.get('batch_no', '')
        medicine.barcode = request.POST.get('barcode', '')
        medicine.purchase_price = request.POST.get('purchase_price')
        medicine.selling_price = request.POST.get('selling_price')
        medicine.stock_quantity = request.POST.get('stock_quantity', 0)
        medicine.damaged_quantity = request.POST.get('damaged_quantity', 0)
        medicine.expiry_date = request.POST.get('expiry_date')
        medicine.save()

        messages.success(request, 'Medicine updated successfully!')
        return redirect('medicine_list')

    return render(request, 'inventory/medicine_form.html', {
        'medicine': medicine,
        'suppliers': suppliers,
        'branches': branches,
        'title': 'Update Medicine'
    })


@login_required
def medicine_delete(request, pk):
    if not is_admin(request.user):
        messages.error(request, 'Only Admin can delete medicines.')
        return redirect('medicine_list')

    medicine = get_object_or_404(Medicine, pk=pk)
    if request.method == 'POST':
        medicine.delete()
        messages.success(request, 'Medicine deleted successfully!')
        return redirect('medicine_list')

    return render(request, 'inventory/medicine_confirm_delete.html', {'medicine': medicine})


@login_required
def stock_transfer(request):
    branches = Branch.objects.all()
    medicines = Medicine.objects.select_related('branch').filter(stock_quantity__gt=0)
    transfers = StockTransfer.objects.select_related('from_branch', 'to_branch').all().order_by('-transferred_at')

    if request.method == 'POST':
        med_id = request.POST.get('medicine_id')
        to_branch_id = request.POST.get('to_branch_id')
        qty = int(request.POST.get('quantity', 0))

        source_med = get_object_or_404(Medicine, id=med_id)
        to_branch = get_object_or_404(Branch, id=to_branch_id)

        if not source_med.branch:
            messages.error(request, 'Source medicine is not assigned to any branch. Assign a branch first!')
            return redirect('stock_transfer')

        if source_med.branch == to_branch:
            messages.error(request, 'Same branch selected! Choose a different destination branch.')
            return redirect('stock_transfer')

        if qty <= 0 or qty > source_med.stock_quantity:
            messages.error(request, 'Invalid quantity or insufficient stock!')
            return redirect('stock_transfer')

        source_med.stock_quantity -= qty
        source_med.save()

        dest_med = Medicine.objects.filter(
            branch=to_branch,
            name__iexact=source_med.name,
            generic_name__iexact=source_med.generic_name
        ).first()

        if dest_med:
            dest_med.stock_quantity += qty
            dest_med.save()
        else:
            Medicine.objects.create(
                branch=to_branch,
                supplier=source_med.supplier,
                name=source_med.name,
                generic_name=source_med.generic_name,
                batch_no=source_med.batch_no,
                barcode=source_med.barcode,
                purchase_price=source_med.purchase_price,
                selling_price=source_med.selling_price,
                stock_quantity=qty,
                expiry_date=source_med.expiry_date
            )

        StockTransfer.objects.create(
            medicine_name=source_med.name,
            from_branch=source_med.branch,
            to_branch=to_branch,
            quantity=qty
        )
        messages.success(request, f'{qty} pcs of {source_med.name} transferred to {to_branch.name}!')
        return redirect('stock_transfer')

    return render(request, 'inventory/stock_transfer.html', {
        'branches': branches,
        'medicines': medicines,
        'transfers': transfers
    })


@login_required
def export_inventory_csv(request):
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="pharmacy_inventory_report.csv"'

    writer = csv.writer(response)
    writer.writerow(['Branch', 'Medicine Name', 'Generic Name', 'Purchase Price', 'Selling Price', 'Stock', 'Damaged', 'Expiry Date'])

    for med in Medicine.objects.select_related('branch').all():
        writer.writerow([
            med.branch.name if med.branch else 'Main',
            med.name,
            med.generic_name,
            med.purchase_price,
            med.selling_price,
            med.stock_quantity,
            med.damaged_quantity,
            med.expiry_date
        ])
    return response