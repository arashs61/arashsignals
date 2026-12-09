(function(){
'use strict';
const target=document.querySelector('#adminReadiness');if(!target)return;
const host=document.createElement('section');host.className='panel platformLab';host.id='launchReadiness';target.after(host);
const add=(tag,text)=>{const node=document.createElement(tag);if(text!==undefined)node.textContent=text;host.append(node);return node;};
add('h2','آمادگی انتشار و فروش اکانت');
add('p','آزمون نرم‌افزار، تنظیم سرویس و تأیید عملکرد مدل جدا هستند. این گزارش دامنه، ایمیل یا پرداخت واقعی را بدون آزمون موفق تأیید نمی‌کند.');
const button=add('button','بررسی آمادگی انتشار');button.type='button';button.className='secondary';
const status=add('p','هنوز بررسی نشده است.');status.setAttribute('role','status');
const checks=add('div');
const labels={ready:'تأیید شده',missing:'شاهد یا تنظیم لازم است',blocked:'نیاز به رفع ایراد',not_required:'برای روش فعلی لازم نیست'};
button.addEventListener('click',async()=>{button.disabled=true;checks.replaceChildren();status.textContent='در حال بررسی شواهد موجود…';
 try{const response=await fetch('/api/admin/launch-readiness',{credentials:'same-origin'});if(!response.ok)throw Error('report_failed');const report=await response.json();
  status.textContent=report.state==='waiting_for_public_environment'?'آماده‌سازی محلی؛ تأیید انتشار پس از تهیه و آزمون محیط عمومی انجام می‌شود.':report.state==='verified_public_workflow'?'جریان انتشار عمومی طبق شواهد موجود تأیید شده است.':'هنوز همهٔ مراحل انتشار تأیید نشده‌اند.';
  for(const check of report.checks||[]){const row=document.createElement('p');row.className='launchCheck';row.dataset.state=check.status;row.textContent=check.title+' — '+(labels[check.status]||'نامشخص')+(check.configured_only?' (فقط وضعیت تنظیم)':'');checks.append(row);}
  const pool=document.createElement('p');pool.textContent='آدرس فاکتور: '+(report.invoice_pool?.configured??'نامشخص')+' تنظیم‌شده، '+(report.invoice_pool?.available??'نامشخص')+' استفاده‌نشده. آدرس مصرف‌شده دوباره تخصیص نمی‌یابد.';checks.append(pool);
 }catch(_){status.textContent='گزارش دریافت نشد؛ نشست مدیر و وضعیت سرور را بررسی کنید.';}finally{button.disabled=false;}
});
})();
