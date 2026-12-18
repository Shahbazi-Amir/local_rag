(() => {
  'use strict';
  const root = document.querySelector('#app');
  if (!root) return;
  const token = document.querySelector('meta[name=factory-token]').content;
  const route = location.pathname;
  const qs = new URLSearchParams(location.search);
  const count = new Intl.NumberFormat('fa-IR');
  const phases = {receiving:'دریافت فایل', extracting:'بررسی و استخراج', converting:'تبدیل به Markdown', converted:'آمادهٔ بازبینی', building:'ساخت دانش', staging:'ثبت پیش‌نویس', staged:'پیش‌نویس ثبت شد', failed:'ناموفق', cancelled:'لغوشده', interrupted:'متوقف‌شده', pending:'در صف'};
  const confidence = {approved:'تأییدشده', converted:'آمادهٔ تأیید', review_required:'نیازمند بازبینی', quarantined:'قرنطینه'};
  const errors = {invalid_or_over_limit_zip:'ZIP خراب، ناایمن یا خارج از محدودیت است.', document_invalid_or_limit:'فایل خراب یا خارج از ظرفیت مبدل است.', unsupported_format:'فرمت فایل پشتیبانی نمی‌شود.', no_converted_documents:'هیچ سندی برای بازبینی تولید نشد.', duplicate_filename:'نام فایل تکراری است.', upload_size_limit:'حجم فایل از سقف مجاز بیشتر است.', upload_batch_limit:'سقف تعداد یا حجم دسته رعایت نشده است.', private_quota:'سهمیهٔ فضای خصوصی کافی نیست.', archive_sha_mismatch:'هش آرشیو تغییر کرده است.', incomplete_upload:'ارسال فایل ناتمام ماند.', upload_timeout:'مهلت دریافت فایل پایان یافت.', expanded_batch_limit:'سقف بازشدهٔ دسته رعایت نشده است.', document_timeout:'مهلت تبدیل سند پایان یافت.', resource_limit:'شرایط منابع مک اجازهٔ ادامه نداد.', factory_busy:'یک پردازش دیگر در حال اجراست.', stale_revision:'نسخهٔ بازبینی تغییر کرده است. صفحه را تازه کنید.', stale_active_version:'نسخهٔ فعال تغییر کرده است. صفحه را تازه کنید.', document_not_approved:'تأیید تبدیل یکی از سندها ثبت نشده است.', explicit_membership_required:'نوع تغییر و سندهای موردنظر را مشخص کنید.', empty_or_unchanged_membership:'عضویت باید تغییر کند و دست‌کم یک سند بماند.', review_note_required:'شمارهٔ شاهد، اصلاح یا دلیل تأیید را در یادداشت ثبت کنید.', invalid_revision:'متن اصلاحی و دلیل تغییر را ثبت کنید.', reviewer_required:'نام بازبین لازم است.', index_model_unconfigured:'مدل E5 برای ساخت دانش پیکربندی نشده است.', encoder_revision_mismatch:'نسخه E5 با نسخه پین‌شده سازگار نیست.', encoder_file_missing:'یکی از فایل‌های مدل E5 در مسیر پین‌شده وجود ندارد.', encoder_sha_mismatch:'هش مدل E5 با پین پروژه یکسان نیست؛ بارگذاری انجام نشد.', legacy_seed_requires_explicit_replace:'این نسخه از پایلوت قبلی است. برای تغییر آن جایگزینی صریح لازم است.', ocr_review_required:'صفحهٔ اسکن به بازبینی انسانی نیاز دارد.', pdf_layout_and_formula_require_review:'ترتیب صفحه، جدول و فرمول را با اصل مقابله کنید.', office_math_requires_review:'فرمول Office Math نیاز به بازبینی دارد.', embedded_visual_or_math_requires_review:'تصویر یا فرمول تعبیه‌شده نیاز به بازبینی دارد.', merged_table_cells_require_review:'سلول‌های ادغام‌شده نیاز به مقابله دارند.'};
  Object.assign(errors, {
    original_sha_mismatch:'فایل اصلی تغییر کرده است. سند را دوباره از منبع معتبر وارد کنید.',
    private_disk_headroom:'فضای آزاد دیسک پس از حفظ حاشیه امن کافی نیست.',
    private_temporary_limit:'خروجی موقت تبدیل از حد مجاز عبور کرد؛ فایل اصلی حفظ شد.',
    invalid_private_storage_entry:'ورودی نامعتبر در فضای خصوصی؛ عملیات متوقف شد.',
    invalid_private_path:'فایل اصلی در فضای خصوصی پروژه یافت نشد.',
    source_metadata_mismatch:'اطلاعات منشأ سند ناسازگار است.',
    duplicate_source_membership:'دو سند با مسیر منبع یکسان انتخاب شده‌اند. فقط نسخهٔ مدنظر را نگه دارید.',
    embedding_block_too_long:'یک بلوک از ظرفیت توکن مدل بزرگ‌تر است. ابتدا جدول یا متن را با حفظ ساختار در بازبینی بخش‌بندی کنید.',
    embedding_table_row_too_long:'یک ردیف کامل جدول از ظرفیت مدل بزرگ‌تر است؛ با حفظ منشأ به بازبینی برگردید.',
    embedding_table_structure_unverified:'مرز ردیف‌های جدول قابل تأیید نیست؛ ساخت دانش متوقف شد.',
    index_tokenizer_unavailable:'توکن‌ساز مدل برای کنترل طول بلوک در دسترس نیست.',
    office_math_correction_required:'فرمول Office Math هنوز به LaTeX تبدیل نشده است. ابتدا متن اصلاحی و یادداشت بازبینی ثبت کنید.',
    empty_document:'یکی از سندها قطعهٔ قابل ایندکس ندارد.',
    pdf_formula_candidate_requires_review:'توان از نشانهٔ صریح PDF بازسازی شده است؛ فرمول را با اصل مقابله کنید.',
    pdf_table_overlap_requires_review:'بخشی از متن و جدول همپوشانی نامطمئن دارند؛ هر دو حفظ شده‌اند.',
    pdf_unmapped_glyphs_require_review:'نویسه‌های نامعتبر یا نگاشت‌نشده در PDF؛ تصحیح Markdown الزامی است.',
    pdf_digit_mapping_review_required:'اختلاف نگاشت رقم و glyph در PDF؛ بازخوانی کامل صفحات مشخص‌شده از روی تصویر اصل لازم است.',
    pdf_digit_audit_incomplete:'ممیزی نگاشت رقم کامل نشد؛ نبود هشدار به معنی صحت اعداد نیست.',
    pdf_page_repair_required:'همه صفحات مشخص‌شده را کامل با اصل مقابله و جداگانه ثبت کنید.',
    pdf_glyph_correction_required:'پیش از تأیید، نویسه‌های نامعتبر را با اصل سند مقابله و تصحیح کنید.',
    office_math_transcribed_review_required:'فرمول ساختاری Office Math به LaTeX تبدیل شده؛ مقابله با اصل لازم است.',
    pdf_reading_order_candidate:'ترتیب جایگزین راست‌به‌چپ پیشنهاد شده؛ با صفحه اصلی مقایسه کنید.',
    scan_base_edit_required:'برای اصلاح متن عمومی، فقط بخش قبل از بازخوانی صفحات اسکن را تغییر دهید. صفحه‌ها جدا ثبت می‌شوند.',
    scan_page_coverage_required:'برای هر صفحهٔ بی‌متن، متن همان صفحه و تأیید مقابله با اصل را ثبت کنید.',
    scan_retranscription_required:'برای تغییر متن عمومی، بازبینی جدید Markdown را ثبت و همه صفحات اسکن را دوباره جداگانه مقابله و ثبت کنید.',
    ocr_page_transcription_required:'صفحهٔ بدون متن از دانش کنار گذاشته شده است. ابتدا متن کامل صفحه را با اصل سند مقابله و در Markdown ثبت کنید؛ سپس دوباره تأیید کنید.',
    unreadable_parts_correction_required:'بخش ناخوانا حذف شده است؛ ابتدا Markdown را با اصل سند مقابله و اصلاح کنید.',
    numeric_change_confirmation_required:'توالی عددها تغییر کرده است. اعداد را با اصل سند مقابله و تأیید جداگانه کنید.',
    invalid_numeric_confirmation:'وضعیت تأیید اعداد معتبر نیست.',
    unchanged_correction:'متن اصلاحی با نسخه فعلی یکسان است.',
    located_pdf_required:'اصلاح موضعی فقط برای PDF دارای مختصات در دسترس است.',
    located_region_not_found:'بلوک یا سلول دارای مختصات معتبر یافت نشد.',
    invalid_located_correction:'متن یا محدوده اصلاحی معتبر نیست. فرمول را در دو علامت دلار بنویسید.',
    invalid_table_cell_mapping:'انتساب سلول به جدول قابل تأیید نیست؛ ساختار جدول را با اصل مقابله کنید.',
    layout_candidate_unavailable:'پیشنهاد ترتیب خواندن موجود نیست.',
    invalid_layout_candidate:'ترتیب پیشنهادی معتبر نیست.',
    active_corpus_unavailable:'ابتدا یک نسخهٔ آزمایشی برای این پیکره فعال کنید.',
    incomplete_factory_publication:'ثبت پیش‌نویس کامل نشده است. وضعیت ساخت دانش را بررسی کنید.',
    reranker_unconfigured:'مدل بازرتبه‌بندی پیکربندی نشده است.',
    reranker_pins_unavailable:'هش‌های مدل بازرتبه‌بندی تأیید نشده‌اند.',
    reranker_files_unexpected:'فایل‌های مدل بازرتبه‌بندی با فهرست مجاز برابر نیستند.',
    reranker_pair_too_long:'زوج پرسش و شاهد از ظرفیت بازرتبه‌بندی بزرگ‌تر است؛ جست‌وجو بدون حذف متن متوقف شد.',
    invalid_retrieval_mode:'روش بازیابی معتبر نیست.',
    invalid_retrieval_limit:'تعداد شواهد باید بین یک تا ده باشد.',
    embedding_query_too_long:'پرسش از ظرفیت توکن مدل E5 بزرگ‌تر است؛ آن را کوتاه‌تر کنید. بخشی از پرسش حذف نشده است.',
    retrieval_failed:'بازیابی معنایی کامل نشد؛ روش دیگری خودکار اجرا نشده است.',
    invalid_question:'پرسش کوتاه و غیرخالی وارد کنید.',
    restart:'پردازش با توقف برنامه قطع شد. از دادهٔ موجود ادامه دهید.',
    not_cancellable:'پردازش به مرز غیرقابل لغو رسیده یا پایان یافته است.',
    markdown_sha_mismatch:'Markdown ذخیره‌شده با هش ثبت‌شده مطابقت ندارد.'
  });
  const msg = code => errors[code] || `عملیات کامل نشد (${code}).`;
  const n = value => count.format(value);
  function el(tag, attrs, ...children) {
    const node = document.createElement(tag);
    for (const [k,v] of Object.entries(attrs || {})) {
      if (k === 'on') { for (const [ev, cb] of Object.entries(v)) node.addEventListener(ev,cb); }
      else if (v !== undefined && v !== null && v !== false) node.setAttribute(k, v === true ? '' : v);
    }
    for (const child of children.flat(Infinity)) if (child !== null && child !== undefined && child !== false) node.append(child);
    return node;
  }
  const p = (text, c) => el('p',{class:c},text);
  const link = (text, href, cls) => el('a',{href,class:cls},text);
  const button = (text, cb, cls) => el('button',{type:'button',class:cls,on:{click:cb}},text);
  const panel = (...body) => el('section',{class:'panel'},body);
  const badge = (text, style='') => el('span',{class:`tag ${style}`},text);
  const field = (title, input) => el('label',{},title,input);
  const label = (state,id) => state.corpora.find(c => c.id === id)?.label || id;
  const hash = value => el('code',{class:'hash'},value || '');
  const date = seconds => new Date(seconds * 1000).toLocaleString('fa-IR');
  const size = value => value >= 1024**2 ? `${n(Math.round(value * 10 / 1024**2) / 10)} MiB` : `${n(Math.ceil(value / 1024))} KiB`;
  function banner(title, help, action) { root.replaceChildren(el('header',{class:'page-header'},el('div',{},el('h1',{},title),p(help,'lead')),action)); }
  function table(headers, rows) {
    return el('div',{class:'scroll'},el('table',{},el('thead',{},el('tr',{},headers.map(x=>el('th',{scope:'col'},x)))),el('tbody',{},rows.map(row=>el('tr',{},row.map(x=>el('td',{},x)))))));
  }
  async function api(endpoint, value, raw=false) {
    const opts = value === undefined ? {} : {method:'POST',headers:{'X-Factory':token,'Content-Type':raw?'application/octet-stream':'application/json'},body:raw?value:JSON.stringify(value)};
    const response = await fetch('/factory/api/'+endpoint,opts);
    const data = await response.json();
    if (!response.ok) throw new Error(msg(data.error));
    return data;
  }
  function showError(node,error) { node.textContent=error.message; }
  function corpusSelect(state, selected) {
    return el('select',{'aria-label':'پیکره',required:true},el('option',{value:''},'انتخاب پیکره'),state.corpora.map(c=>el('option',{value:c.id,selected:c.id===selected},`${c.label} · ${c.id}`)));
  }
  function statusTag(job) { return badge(phases[job.phase] || job.phase, job.phase==='failed'?'bad':job.phase==='cancelled'?'warn':''); }
  function destination(job) { return (job.kind==='index'?'/factory/build?':'/factory/upload?')+new URLSearchParams({job:job.id,corpus:job.corpus}); }
  function dashboard(state) {
    banner('پیشخوان کارخانهٔ اسناد','از فایل منبع تا Markdown بازبینی‌شده و دانش نسخه‌دار.',link('ورود منابع','/factory/upload','button'));
    const tiles = [[n(state.corpora.length),'پیکره'],[n(state.documents.length),'سند تبدیل‌شده'],[state.gemini?'Gemini':state.generation_configured?'محلی':'فقط شواهد','حالت پاسخ']];
    root.append(el('div',{class:'metrics'},tiles.map(([value,text])=>el('section',{class:'metric'},el('strong',{},value),el('small',{},text)))));
    const st=state.storage;
    if(st) root.append(panel(el('h2',{},'فضای خصوصی'),p('مصرف: '+size(st.used_bytes)+' از '+size(st.limit_bytes)),p('فضای قابل تخصیص فعلی: '+size(st.admissible_bytes)+' · ذخیره امن دیسک: '+size(st.disk_reserve_bytes),'muted'),st.over_quota||st.disk_low?p('فضای کافی نیست؛ داده موجود حذف نمی‌شود.','notice'):null));
    root.append(panel(el('h2',{},'کارهای اخیر'),state.jobs.length?table(['پیکره','عملیات','وضعیت','زمان','جزئیات'],state.jobs.slice(0,10).map(j=>[label(state,j.corpus),j.kind==='index'?'ساخت دانش':'تبدیل',statusTag(j),date(j.updated),link('مشاهده',destination(j))])):p('هنوز کاری ثبت نشده است.','empty')));
  }
  function corpusPage(state) {
    banner('پیکره‌ها','پیکره را انتخاب کنید. افزودن، جایگزینی و حذف عضویت در صفحهٔ ساخت دانش انجام می‌شوند.');
    const rows = state.corpora.map(c=>[c.label,el('bdi',{},c.id),c.active?badge('نسخهٔ فعال'):badge('بدون نسخه'),el('div',{class:'bar'},link('ورود و تبدیل',`/factory/upload?corpus=${encodeURIComponent(c.id)}`),link('ساخت دانش',`/factory/build?corpus=${encodeURIComponent(c.id)}`),c.active&&link('شواهد',`/factory/evidence?corpus=${encodeURIComponent(c.id)}`),c.active&&state.generation_configured&&link('چت',`/chat?corpus=${encodeURIComponent(c.id)}`))]);
    const slug=el('input',{id:'corpus-id',dir:'ltr',required:true,pattern:'[a-z][a-z0-9_-]{0,62}',placeholder:'research-notes'});
    const name=el('input',{id:'corpus-label',required:true,maxlength:120,placeholder:'یادداشت‌های پژوهش'});
    const err=p('','error'); err.setAttribute('role','status');
    const form=el('form',{on:{submit:async ev=>{ev.preventDefault();try{await api('corpora',{id:slug.value,label:name.value});location.href=`/factory/upload?corpus=${encodeURIComponent(slug.value)}`;}catch(e){showError(err,e);}}}},el('h2',{},'ایجاد پیکره'),field('نام نمایشی',name),field('شناسهٔ لاتین',slug),el('button',{},'ایجاد پیکره'),err);
    root.append(el('div',{class:'grid'},panel(rows.length?table(['نام','شناسه','وضعیت','عملیات'],rows):p('هنوز پیکره‌ای ثبت نشده است.')),panel(form)));
  }
  function jobView(target, job, state) {
    target.replaceChildren(el('div',{class:'bar'},el('h2',{},job.kind==='index'?'وضعیت ساخت دانش':'وضعیت تبدیل'),statusTag(job)));
    const facts = [[job.id,'شناسه کار'],[`${n(Math.round(Math.max(0,job.updated-job.created)))} ثانیه`,'زمان سپری‌شده'],[job.current_file||label(state,job.corpus),'فایل جاری / پیکره']];
    const steps={loading_model:'بارگذاری مدل محلی',validating_token_lengths:'کنترل طول توکن',embedding:'ساخت بردارها',publishing_draft:'ثبت پیش‌نویس'};
    if(job.step) facts.push([steps[job.step]||job.step,'مرحلهٔ ساخت']);
    if (job.files_total!=null) facts.push([`${n(job.files_done)} / ${n(job.files_total)}`,'فایل'],[n(job.blocks_done),'بلوک']);
    if (job.pages_total!=null) facts.push([`${n(job.pages_done)} / ${n(job.pages_total)}`,'صفحهٔ فایل جاری']);
    if (job.chunks!=null) facts.push([n(job.chunks),'قطعه'],[n(job.reused_chunks||0),'بردار بازاستفاده'],[n(job.batches_done||0),'batch'],[n(job.cache_hits||0),'ورودی از کش'],[`${n(job.inputs_done||0)} / ${n(job.inputs_total||0)}`,'ورودی مدل']);
    target.append(el('dl',{},facts.map(([v,k])=>el('div',{},el('dt',{},k),el('dd',{},k==='شناسه کار'?hash(v):v)))));
    if (['extracting','converting','building','staging'].includes(job.phase)) {
      const units=job.phase==='converting'?[job.files_done,job.files_total]:job.phase==='building'?[job.inputs_done,job.inputs_total]:[];
      target.append(el('progress',{'aria-label':'پیشرفت پردازش',max:units[1]>0?units[1]:undefined,value:units[1]>0?units[0]:undefined}));
    }
    if (job.error) target.append(p(msg(job.error),'notice'));
    if (job.rejected?.length) target.append(table(['فایل ردشده','علت'],job.rejected.map(x=>[x.name,msg(x.reason)])));
    const err=p('','error');
    const controls=el('div',{class:'bar toolbar'});
    if (['extracting','converting','building'].includes(job.phase)) controls.append(button('لغو پردازش',async()=>{try{await api(`jobs/${job.id}/cancel`,{});err.textContent='درخواست لغو ثبت شد.';}catch(e){showError(err,e);}},'danger'));
    if (['cancelled','failed','interrupted'].includes(job.phase)) controls.append(button('ادامه با دادهٔ موجود',async()=>{try{await api(`jobs/${job.id}/retry`,{});watch(target,job.id,state);}catch(e){showError(err,e);}},'quiet'));
    if (job.phase==='receiving' && job.uploads?.length) controls.append(button('شروع تبدیل فایل‌های دریافت‌شده',async()=>{try{await api(`jobs/${job.id}/start`,{});watch(target,job.id,state);}catch(e){showError(err,e);}},'quiet'));
    if (job.documents?.length) controls.append(link('بازبینی سندها',`/factory/review?job=${job.id}`,'button'),link('دانلود ZIP مشتقات',`/factory/api/jobs/${job.id}/bundle`,'button quiet'));
    if (job.draft) controls.append(link('رفتن به نسخه‌ها','/versions','button'),hash(job.draft.id));
    target.append(controls,err);
  }
  async function watch(target,id,state) {
    const marker=Symbol();target.watch=marker;
    try {
      while(target.watch===marker) {
        const job=await api(`jobs/${id}`); if(target.watch!==marker) return;
        jobView(target,job,state);
        if(!['extracting','converting','building','staging'].includes(job.phase)) return;
        await new Promise(resolve=>setTimeout(resolve,750));
      }
    } catch(e) { target.append(p(e.message,'error'),button('بازیابی وضعیت',()=>watch(target,id,state),'quiet')); }
  }
  function uploadPage(state) {
    banner('ورود و تبدیل','فایل‌ها به Markdown و پروندهٔ منشأ تبدیل می‌شوند. ساخت دانش مرحلهٔ جداگانه است.');
    const select=corpusSelect(state,qs.get('corpus'));
    const picker=el('input',{type:'file',multiple:true,id:'sources',accept:'.zip,.md,.markdown,.txt,.csv,.pdf,.docx,.html,.htm'});
    const listing=el('div',{id:'selected-files'}), feedback=p('','error'), work=panel(p('پس از شروع، وضعیت دسته در اینجا دیده می‌شود.','empty'));work.classList.add('job');
    feedback.setAttribute('role','status');
    let files=[];
    function choose(source){files=Array.from(source);listing.replaceChildren(files.length?table(['فایل','نوع','حجم'],files.map(f=>[el('bdi',{},f.name),f.name.split('.').pop().toUpperCase(),size(f.size)])):p('فایلی انتخاب نشده است.','muted'));}
    picker.addEventListener('change',()=>choose(picker.files));
    const drop=el('div',{class:'drop',on:{dragover:e=>{e.preventDefault();drop.classList.add('drag');},dragleave:()=>drop.classList.remove('drag'),drop:e=>{e.preventDefault();drop.classList.remove('drag');choose(e.dataTransfer.files);}}},field('فایل یا ZIP را اینجا رها یا انتخاب کنید',picker));
    const submit=el('button',{type:'submit'},'شروع تبدیل');
    const form=el('form',{on:{submit:async e=>{e.preventDefault();feedback.textContent='';submit.disabled=true;const bad=[];try{
      if(!files.length || !select.value) throw new Error('پیکره و دست‌کم یک فایل را انتخاب کنید.');
      if(files.length>state.limits.count || files.reduce((x,file)=>x+file.size,0)>state.limits.batch) throw new Error(msg('upload_batch_limit'));
      const job=await api('jobs',{corpus:select.value});
      history.replaceState(null,'',destination(job));
      for(let i=0;i<files.length;i++){const f=files[i];feedback.textContent=`دریافت ${n(i+1)} از ${n(files.length)} · ${f.name}`;try{await api(`jobs/${job.id}/files?name=${encodeURIComponent(f.name)}`,f,true);}catch(err){bad.push(`${f.name} — ${err.message}`);}}
      try{await api(`jobs/${job.id}/start`,{});}catch(err){bad.push(err.message);}
      feedback.textContent=bad.join(' · ');watch(work,job.id,state);
    }catch(err){showError(feedback,err);}finally{submit.disabled=false;}}}},field('پیکره',select),drop,listing,submit,feedback);
    choose([]);
    root.append(el('div',{class:'grid'},panel(form,p('PDF متن‌دار، Markdown، TXT، CSV، DOCX، HTML و ZIP. سقف هر فایل ۱۶ MiB، دسته ۳۲ MiB، ۲۰۰ مدخل و متن ساده ۲ MiB. سقف فضای خصوصی: '+size(state.limits.private)+'.','muted'),link('ایجاد پیکره','/factory/corpora')),work));
    if(qs.has('job')) watch(work,qs.get('job'),state);
  }
  function previewBlock(block) {
    const where = [block.page&&`صفحه ${n(block.page)}`,block.part,block.bbox&&block.bbox.map(x=>Math.round(x)).join(', ')].filter(Boolean).join(' · ');
    let content;
    if(block.type==='table' && block.rows?.length) content=table(block.rows[0],block.rows.slice(1));
    else if(block.type==='formula'||block.type==='code') content=el('pre',{'aria-label':block.type==='formula'?'کد LaTeX':'کد'},block.text);
    else if(block.type==='heading') content=el('h3',{dir:'auto'},block.text.replace(/^#{1,6}\s+/,''));
    else content=el('p',{dir:'auto'},block.text);
    const provenance=el('details',{},el('summary',{},'مختصات شاهد'),el('bdi',{},where));
    if(block.math_method) provenance.append(p(block.math_method,'muted'));
    if(block.native_text) provenance.append(el('pre',{},block.native_text));
    if(block.manual_scan_transcription) provenance.append(p('بازخوانی دستی از همین صفحه؛ بدون مختصات native.','notice'));
    if(block.located_correction) provenance.append(p('متن بازبینی‌شده؛ مختصات متعلق به اصل سند و بازه متعلق به Markdown اصلاحی است.','notice'),el('pre',{},block.source_text));
    if(block.suppressed_text_blocks?.length) provenance.append(p(`${n(block.suppressed_text_blocks.length)} بلوک تکراری متن در پروندهٔ منشأ حفظ شده است.`,'muted'));
    if(block.cells?.length){
      provenance.append(p('مختصات سلول‌ها در پروندهٔ منشأ کامل موجود است.','muted'));
      provenance.append(table(['ردیف','ستون','محل'],block.cells.slice(0,30).map(c=>[n(c.row),n(c.column),el('bdi',{},c.part+(c.bbox?' · '+c.bbox.map(x=>Math.round(x)).join(', '):''))])));
      if(block.cells.length>30) provenance.append(p('۳۰ سلول نخست در پیش‌نمایش؛ همه در JSON.','muted'));
    }
    return el('div',{},content,provenance);
  }
  async function reviewPage(state) {
    if(!qs.has('doc')){
      banner('بازبینی Markdown','متن، جدول، فرمول و منشأ هر سند را پیش از تأیید کنترل کنید.');
      const rows=state.documents.filter(d=>!qs.has('job')||d.job===qs.get('job'));
      root.append(panel(rows.length?table(['سند','پیکره','بلوک','وضعیت','عملیات'],rows.map(d=>[el('bdi',{},d.source.name),label(state,d.corpus),n(d.blocks),badge(confidence[d.status],d.status==='review_required'?'warn':''),link('بازبینی',`/factory/review?doc=${d.id}`)])):p('هیچ سندی برای بازبینی آماده نیست.','empty')));return;
    }
    const id=qs.get('doc'), data=await api(`docs/${id}`), doc=data.document, side=data.sidecar;
    banner(doc.source.name,`${label(state,doc.corpus)} · بازبینی ${n(doc.revision)}`,link('همهٔ سندها','/factory/review','button quiet'));
    const path=`/factory/api/docs/${id}`;
    const downloads=el('div',{class:'bar toolbar'},link('دانلود Markdown',path+'/markdown','button'),link('پروندهٔ منشأ',path+'/sidecar','button quiet'),link('اصل فایل',path+'/original','button quiet'));
    const preview=panel(el('h2',{},'پیش‌نمایش Markdown'),...side.blocks.map(previewBlock)); preview.classList.add('preview');
    if(side.blocks.some(b=>b.type==='formula')) preview.prepend(p('فرمول‌ها به صورت کد LaTeX نمایش داده می‌شوند؛ با اصل سند مقابله کنید.','muted'));
    if(!side.blocks.length) preview.append(p('بلوک قابل استفاده در این سند پیدا نشد.','notice'));
    const err=p('','error');err.setAttribute('role','status');
    const reviewer=el('input',{id:'reviewer',maxlength:120,placeholder:'نام بازبین'}), note=el('textarea',{id:'review-note',maxlength:2000,placeholder:'صفحه، محدوده، دلیل یا اصلاح انجام‌شده'});
    const numberCheck=el('input',{id:'confirm-numbers',type:'checkbox'});
    async function change(edited,approve,layout=false,blockPatch=undefined,scanPages=undefined,repairPages=undefined){try{await api(`docs/${id}/review`,{revision:doc.revision,reviewer:reviewer.value,note:note.value,layout,confirm_numbers:numberCheck.checked,block_patch:blockPatch,scan_pages:scanPages,repair_pages:repairPages,...(edited===undefined?{approve}:{edited})});location.reload();}catch(e){showError(err,e);}}
    const repair=side.repair_required_pages||[];
    if(repair.length){
      const carried=Boolean(side.page_repair_coverage);
      const rows=[];
      const rowBox=el('div',{});
      const extra=el('input',{id:'repair-extra-page',type:'number',min:1,max:side.pdf_page_count,step:1,value:1});
      const repairMessage=p('','error');
      repairMessage.setAttribute('role','status');
      function addRepairRow(page,isNew=false){
        const area=el('textarea',{id:'repair-page-'+page,dir:'auto',maxlength:262144});
        area.value=side.blocks.filter(b=>b.page===page&&b.manual_page_repair).map(b=>b.text).join('\n\n');
        const prior=area.value;
        const check=el('input',{type:'checkbox',id:'repair-attest-'+page});
        const hits=side.digit_audit?.pages?.find(p=>p.page===page)?.disagreements||[];
        const mustSubmit=!carried||isNew;
        const view=el('section',{},el('h3',{},'صفحه '+n(page)),
          p('اختلاف نگاشت رقم: '+n(hits.length)+' · از تصویر اصل استفاده کنید؛ رقم پیشنهادی خودکار نیست.','notice'),
          carried&&!isNew?p('بازخوانی قبلی معتبر است. فقط اگر می‌خواهید این صفحه را دوباره ثبت کنید، متن و تأیید آن را تغییر دهید.','muted'):null,
          button('نمایش اصل همین صفحه',()=>{
            const pageNumber=document.querySelector('#pdf-page-number');
            const display=document.querySelector('#show-pdf-page');
            if(pageNumber&&display){pageNumber.value=page;display.click();display.scrollIntoView({block:'center'});}
          },'quiet'),
          field('متن کامل صفحه، با جدول و فرمول Markdown',area),field('تمام صفحه را با اصل مقابله کرده‌ام.',check));
        rows.push({page,area,check,view,mustSubmit,prior});
        rowBox.append(view);
      }
      repair.forEach(page=>addRepairRow(page));
      function submitRepair(){
        if(rows.some(r=>r.area.value!==r.prior&&!r.check.checked)){
          repairMessage.textContent='صفحه‌ای که متن آن تغییر کرده باید جداگانه تأیید شود.';return;
        }
        const selected=rows.filter(r=>r.mustSubmit||r.check.checked);
        if(!selected.length||selected.some(r=>!r.check.checked||!r.area.value.trim())){
          repairMessage.textContent='متن کامل و تأیید همه صفحات جدید یا انتخاب‌شده لازم است.';return;
        }
        repairMessage.textContent='';
        change(undefined,false,false,undefined,undefined,selected.map(r=>({page:r.page,text:r.area.value,attested:r.check.checked})));
      }
      preview.prepend(panel(el('h2',{},'جایگزینی کامل صفحات مشکوک'),p(carried?
        'بازخوانی ثبت‌شده صفحات قبلی حفظ و در بازبینی تازه دوباره با هش بررسی می‌شود؛ می‌توانید صفحه‌ای دیگر را اضافه کنید.':
        'برای نخستین ثبت، همه صفحات مشکوک تعیین‌شده لازم‌اند؛ می‌توانید صفحه دیگری نیز اضافه کنید. مختصات متن جدید فقط در سطح صفحه است.','notice'),
        rowBox,field('شماره صفحه دیگر برای بازخوانی',extra),
        el('button',{id:'repair-add-page',type:'button',class:'quiet',on:{click:()=>{
          const page=Number(extra.value);
          if(!Number.isInteger(page)||page<1||page>side.pdf_page_count||rows.some(r=>r.page===page)){
            repairMessage.textContent='شماره صفحه معتبر و جدید وارد کنید.';return;
          }
          repairMessage.textContent='';addRepairRow(page,true);
        }}},'افزودن صفحه برای بازخوانی'),repairMessage,
        button('ثبت بازخوانی صفحات مشکوک',submitRepair)));
    }
    if(!repair.length&&side.pages_without_text?.length){
      const rows=side.pages_without_text.map(page=>{
        const area=el('textarea',{id:'scan-page-'+page,dir:'auto',maxlength:262144});
        area.value=side.blocks.find(b=>b.page===page&&b.manual_scan_transcription)?.text||'';
        const check=el('input',{type:'checkbox',id:'scan-attest-'+page});
        return {page,area,check,view:el('section',{},el('h3',{},'صفحه '+n(page)),field('متن بازخوانی‌شده همان صفحه',area),field('تمام متن این صفحه را با اصل مقابله کرده‌ام.',check))};
      });
      preview.prepend(panel(el('h2',{},'بازخوانی جداگانه صفحات اسکن'),p('از اصل فایل، شماره صفحه را بررسی کنید. تغییر متن صفحه دیگر پوشش محسوب نمی‌شود. متن دستی فقط منشأ در سطح صفحه دارد، نه مختصات OCR. همه صفحه‌ها را ثبت کنید.','notice'),...rows.map(r=>r.view),button('ثبت بازخوانی صفحات اسکن',()=>change(undefined,false,false,undefined,rows.map(r=>({page:r.page,text:r.area.value,attested:r.check.checked}))))));
    }
    if(doc.source.name.toLowerCase().endsWith('.pdf')){
      const number=el('input',{id:'pdf-page-number',type:'number',min:1,max:side.pdf_page_count||10000,step:1,value:repair[0]||side.pages_without_text?.[0]||1});
      const imageBox=el('div',{class:'pdf-original'}), extracted=el('div',{class:'pdf-extracted'}), feedback=p('','error');
      feedback.setAttribute('role','status');
      let selected=0;
      function showPage(){
        const page=Number(number.value);
        if(!Number.isInteger(page)||page<1||page>(side.pdf_page_count||10000)){feedback.textContent='شماره صفحه معتبر نیست.';return;}
        selected=page;
        feedback.textContent='در حال نمایش محلی صفحه '+n(page)+'…';
        const img=el('img',{id:'pdf-page-image',alt:'تصویر اصل صفحه '+n(page),on:{
          load:()=>{if(selected===page&&imageBox.contains(img))feedback.textContent='تصویر اصل صفحه '+n(page);},
          error:()=>{if(selected===page&&imageBox.contains(img)){feedback.textContent='نمایش صفحه ممکن نشد؛ شماره صفحه، فایل اصلی و وضعیت پردازش را بررسی کنید.';imageBox.replaceChildren();}}
        }});
        imageBox.replaceChildren(img);
        img.src=path+'/pdf-page?number='+page;
        const blocks=side.blocks.filter(b=>b.page===page);
        const excluded=(side.excluded_parts||[]).filter(b=>b.page===page);
        const risks=blocks.filter(b=>/[\uFFFD\p{Co}]/u.test(b.text));
        const differences=side.digit_audit?.pages?.find(p=>p.page===page)?.disagreements||[];
        const shown=differences.slice(0,100);
        const digitRegions=differences.length&&el('details',{id:'digit-risk-regions',open:true},
          el('summary',{},'محدوده‌های اختلاف نگاشت رقم ('+n(differences.length)+')'),
          p('اعداد زیر فقط مقایسهٔ استخراج و نگاشت فونت هستند؛ هیچ‌کدام بدون مقابلهٔ تصویر اصل، عدد صحیح قطعی نیست. مختصات در دستگاه مختصات متن PDF، برحسب point، ثبت شده‌اند.','notice'),
          table(['مختصات PDF','رقم استخراج‌شده','رقم نگاشت فونت'],shown.map(d=>[
            el('bdi',{dir:'ltr'},d.bbox.map(x=>Math.round(x*10)/10).join(', ')),
            d.extracted_decimal===null?'بدون رقم معتبر':n(d.extracted_decimal),
            n(d.embedded_map_decimal)
          ])),
          differences.length>shown.length&&p('۱۰۰ مورد اول نمایش داده شده‌اند؛ همه محدوده‌ها در پرونده منشأ موجودند.','muted'));
        extracted.replaceChildren(el('h3',{},'متن و ساختار ثبت‌شده صفحه '+n(page)),
          p('بلوک: '+n(blocks.length)+' · نویسه مشکوک: '+n(risks.length)+' · کنارگذاشته‌شده: '+n(excluded.length),'muted'),
          repair.includes(page)&&p('صفحه نیازمند بازخوانی کامل است؛ اختلاف‌های ثبت‌شده نشانه بررسی‌اند، نه عدد صحیح قطعی.','notice'),
          digitRegions,
          side.pages_without_text?.includes(page)&&p('این صفحه لایه متن قابل استفاده نداشته است. بازخوانی دستی جداگانه لازم است.','notice'),
          !blocks.length&&p('بلوک دارای منشأ این صفحه موجود نیست؛ در اصلاح عمومی، نگاشت صفحه لزوماً حفظ نمی‌شود.','notice'),
          ...blocks.map(b=>el('section',{},/[\uFFFD\p{Co}]/u.test(b.text)&&badge('نویسه مشکوک','warn'),previewBlock(b))),
          ...excluded.map(b=>el('section',{},badge('کنارگذاشته‌شده','warn'),p(b.part+' · '+b.reason,'muted'),el('pre',{},b.text))));
      }
      const compare=panel(el('h2',{},'مقابله با اصل صفحه PDF'),
        p('نمایش درخواستی و محلی از فایل اصلی با هش کنترل‌شده؛ تصویر OCR یا تأیید علمی نیست. متن سمت دیگر از sidecar همین بازبینی است.','notice'),
        field(side.pdf_page_count?'شماره صفحه (۱ تا '+n(side.pdf_page_count)+')':'شماره صفحه',number),
        el('button',{id:'show-pdf-page',type:'button',class:'quiet',on:{click:showPage}},'نمایش اصل صفحه'),feedback,
        el('div',{class:'pdf-review-grid'},imageBox,extracted));
      preview.prepend(compare);
    }
    const eligible=side.blocks.filter(b=>b.page&&b.bbox&&(['paragraph','formula'].includes(b.type)||(b.type==='table'&&b.cells?.some(c=>c.bbox))));
    if(!repair.length&&eligible.length&&side.parser.includes(':pdf.')){
      const target=el('select',{id:'located-target'},el('option',{value:''},'انتخاب محدودهٔ موجود'),eligible.map(b=>el('option',{value:b.id},`صفحه ${n(b.page)} · ${b.part} · ${b.text.slice(0,55)}`)));
      const cell=el('select',{id:'located-cell'}), area=el('textarea',{id:'located-text',dir:'auto',maxlength:16384});
      const detail=el('div',{}), submit=button('ثبت اصلاح موضعی',()=>{const b=eligible.find(b=>b.id===target.value);if(!b)return;change(undefined,false,false,{block_id:b.id,text:area.value,...(b.type==='table'?{cell_part:cell.value}:{})});},'quiet');
      function cellChanged(){const b=eligible.find(b=>b.id===target.value);const c=b?.cells?.find(c=>c.part===cell.value);area.value=c?.text||'';detail.replaceChildren(c?p(`${c.part} · ${c.bbox.map(x=>Math.round(x)).join(', ')}`,'muted'):null);}
      function targetChanged(){const b=eligible.find(b=>b.id===target.value);submit.disabled=!b;area.disabled=!b;cell.disabled=!b||b.type!=='table';cell.replaceChildren(...(b?.type==='table'?b.cells.filter(c=>c.bbox).map(c=>el('option',{value:c.part},`ردیف ${n(c.row)}، ستون ${n(c.column)} · ${c.text.slice(0,45)}`)):[]));if(b?.type==='table'){cellChanged();}else{area.value=b?.text||'';detail.replaceChildren(b?p(`${b.part} · ${b.bbox.map(x=>Math.round(x)).join(', ')}`,'muted'):null);}}
      target.addEventListener('change',targetChanged);cell.addEventListener('change',cellChanged);targetChanged();
      preview.prepend(el('details',{id:'located-editor'},el('summary',{},'اصلاح موضعی با حفظ مختصات'),p('بلوک یا سلول واقعی را انتخاب کنید. اصلاح از روی اصل فایل انجام می‌شود؛ محدوده جدید برای بخش ناموجود ساخته نمی‌شود.','notice'),field('بلوک منبع',target),field('سلول جدول (در صورت انتخاب جدول)',cell),detail,field('متن اصلاحی',area),submit));
    }
    const audit=side.correction?.numbers;
    if(audit?.changed) preview.prepend(panel(el('h3',{},'تغییر عدد ثبت‌شده'),p('بازبین تغییر عدد را تأیید کرده است؛ این ثبت جای داوری مستقل نیست.','notice'),p('قبل: '+audit.before.first_32.join(' · ')),p('بعد: '+audit.after.first_32.join(' · ')),p(`تعداد توکن‌ها: ${n(audit.before.count)} → ${n(audit.after.count)}`)));
    if(!repair.length&&side.layout_candidates?.length){
      const byId=new Map(side.blocks.map(b=>[b.id,b]));
      const alternatives=side.layout_candidates.map(candidate=>el('section',{},el('h3',{},`صفحه ${n(candidate.page)}`),...candidate.ordered_ids.map(id=>previewBlock(byId.get(id)))));
      preview.append(el('details',{},el('summary',{},'پیشنهاد ترتیب خواندن راست‌به‌چپ'),p('این پیشنهاد متن یا مختصات را تغییر نمی‌دهد. پس از مقابله با اصل، نام و یادداشت بازبین را وارد کنید.','notice'),alternatives,button('ثبت ترتیب پیشنهادی به‌عنوان بازبینی جدید',()=>change(undefined,false,true),'quiet')));
    }
    if(side.excluded_parts?.length){
      preview.append(el('details',{},el('summary',{},`بخش‌های کنارگذاشته‌شده (${n(side.excluded_parts.length)})`),p('این متن‌ها در Markdown و دانش وارد نشده‌اند. برای اصلاح به اصل سند مراجعه کنید.','notice'),
        ...side.excluded_parts.slice(0,30).map(b=>el('section',{},p(b.part,'muted'),p(b.reason,'muted'),el('pre',{},b.text))),
        side.excluded_parts.length>30&&p('همه موارد در پرونده منشأ موجودند.','muted')));
    }
    if(side.quality_audit?.duplicate_parts?.length) preview.append(p(`${n(side.quality_audit.duplicate_parts.length)} تکرار متنی شناسایی شد؛ برای حفظ منشأ حذف نشده است.`,'muted'));
    const edit=el('textarea',{id:'markdown-editor',class:'markdown-input',dir:'ltr'});edit.value=side.scan_coverage?data.markdown.slice(0,side.scan_coverage.base_end):data.markdown;
    if(!repair.length) preview.append(el('details',{},el('summary',{},'متن Markdown و ثبت اصلاح'),side.scan_coverage&&p('ویرایش متن پایه، بازخوانی صفحات اسکن را در نسخه جدید حذف می‌کند. پس از ذخیره، متن هر صفحه را دوباره ثبت کنید.','notice'),field('Markdown',edit),button('ذخیرهٔ بازبینی جدید',()=>change(edit.value,false),'quiet')));
    const info=panel(el('h2',{},'منشأ و کیفیت'),badge(confidence[doc.status],doc.status==='approved'?'':'warn'),p(`مبدل ${side.parser}`),p('SHA-256 اصل'),hash(doc.source.sha256),p('SHA-256 Markdown'),hash(side.markdown_sha256),doc.source.archive_name&&p(`${doc.source.archive_name} / ${doc.source.original_member}`),doc.source.archive_sha256&&hash(doc.source.archive_sha256),side.pages_without_text?.length&&p(`صفحات فاقد متن: ${side.pages_without_text.map(n).join('، ')}`,'notice'),side.warnings?.map(w=>p(msg(w),'notice')),field('بازبین',reviewer),field('یادداشت بازبینی',note),field('در صورت تغییر اعداد، توالی و مقدار را با اصل سند مقابله کرده‌ام.',numberCheck),button('تأیید تبدیل',()=>change(undefined,true)),err,doc.approved&&p(`تأیید ثبت‌شده: ${doc.approved.reviewer}`),link('ساخت دانش پیکره',`/factory/build?corpus=${encodeURIComponent(doc.corpus)}`));
    root.append(downloads,el('div',{class:'grid review-grid'},preview,info));
  }
  function buildPage(state) {
    banner('ساخت دانش RAG','تأیید Markdown و ساخت دانش دو عملیات جدا هستند. نسخهٔ فعال تا تأیید آزمایشی تغییر نمی‌کند.',link('نسخه‌ها','/versions','button quiet'));
    const selected=qs.get('corpus');
    const select=corpusSelect(state,selected), modes={append:'افزودن به عضویت فعال',replace:'جایگزینی کامل عضویت',remove:'حذف از عضویت نسخهٔ بعدی (نه حذف دائمی)'};
    const mode=el('select',{id:'membership-mode',required:true},el('option',{value:''},'انتخاب عملیات'),Object.entries(modes).map(([v,t])=>el('option',{value:v},t)));
    const options=el('div',{id:'available-docs'}), work=panel(p('پس از درخواست صریح، نتیجهٔ ساخت در اینجا دیده می‌شود.','empty'));work.classList.add('job');
    const err=p('','error');err.setAttribute('role','status');
    function render(){const corpus=state.corpora.find(c=>c.id===select.value);const docs=state.documents.filter(d=>d.corpus===select.value&&(mode.value==='remove'?(corpus?.active_documents||[]).includes(d.id):d.approved));options.replaceChildren(...(docs.length?docs.map(d=>field(d.source.name,el('input',{type:'checkbox',name:'document',value:d.id}))):[p('سند منطبق با این پیکره و عملیات وجود ندارد.','empty')]));}
    select.addEventListener('change',render);mode.addEventListener('change',render);render();
    const form=el('form',{on:{submit:async e=>{e.preventDefault();try{const selection=Array.from(options.querySelectorAll('input:checked'),x=>x.value);const corpus=state.corpora.find(c=>c.id===select.value);const job=await api('build',{corpus:select.value,mode:mode.value,expected:corpus?.active||null,selection});history.replaceState(null,'',destination(job));watch(work,job.id,state);}catch(errValue){showError(err,errValue);}}}},field('پیکره',select),field('تغییر عضویت',mode),options,p('نسخهٔ تازه برای ارسال به Gemini به سیاست پین‌شدهٔ جداگانه نیاز دارد.','notice'),el('button',{id:'build-submit',disabled:!state.index_configured},'ساخت دانش و ثبت پیش‌نویس'),state.index_configured?null:p('برای ساخت دانش، کارخانه را با مسیر مدل محلی E5 راه‌اندازی کنید. ورود و بازبینی بدون مدل فعال است.','notice'),err);
    root.append(el('div',{class:'grid'},panel(form),work));if(qs.has('job')) watch(work,qs.get('job'),state);
  }
  function evidencePage(state) {
    banner('جست‌وجوی شواهد محلی','روش واژگانی، معنایی یا ترکیبی را از نسخهٔ فعال انتخاب کنید. هیچ پرسش یا متن سندی به API خارجی ارسال نمی‌شود.');
    const select=corpusSelect({...state,corpora:state.corpora.filter(c=>c.active)},qs.get('corpus'));
    const question=el('textarea',{id:'evidence-question',maxlength:1024,required:true,dir:'auto',placeholder:'عبارت مورد جست‌وجو'});
    // A chat link carries the user's question in a fragment, not a server
    // request. No search or external dispatch happens until the user submits.
    const chatQuestion=new URLSearchParams(location.hash.slice(1)).get('q');
    if(chatQuestion && chatQuestion.length<=1024) question.value=chatQuestion;

    const modes={sparse:'واژگانی (BM25)',dense:'معنایی (E5)',hybrid:'ترکیبی (E5 + BM25)',reranked:'ترکیبی + بازرتبه‌بندی (mMARCO)'};
    const method=el('select',{id:'evidence-mode'},Object.entries(modes).map(([value,label])=>
      el('option',{value,disabled:(value!=='sparse'&&!state.index_configured)||(value==='reranked'&&!state.reranker_configured)},label)));
    const limit=el('select',{id:'evidence-limit'},[3,5,10].map(v=>el('option',{value:v,selected:v===5},n(v))));
    const result=panel(p('نتیجهٔ جست‌وجو در اینجا دیده می‌شود.','empty'));
    result.setAttribute('aria-live','polite');
    const submit=el('button',{type:'submit'},'جست‌وجوی شواهد');
    const form=el('form',{on:{submit:async ev=>{
      ev.preventDefault();submit.disabled=true;
      result.replaceChildren(p('در حال جست‌وجوی نسخهٔ فعال…','muted'));
      try{
        const data=await api('evidence',{corpus:select.value,question:question.value,mode:method.value,top_k:Number(limit.value)});
        result.replaceChildren(el('h2',{},'شواهد بازیابی‌شده'),p('این موارد پاسخ تولیدشده یا تضمین پاسخ‌پذیری نیستند.','notice'),p('روش: '+modes[data.mode.split('_')[1]]),p('نسخهٔ فعال'),hash(data.version_id));
        if(data.encoder_revision) result.append(p('نسخهٔ E5','muted'),hash(data.encoder_revision));
        if(data.reranker_revision) result.append(p('نسخهٔ بازرتبه‌بندی','muted'),hash(data.reranker_revision));
        if(!data.hits.length) result.append(p(data.mode==='local_sparse_retrieval'?'شاهدی با تطابق واژگانی پیدا نشد.':'شاهدی بازیابی نشد.','empty'));
        for(const hit of data.hits){
          const c=hit.evidence;
          result.append(el('article',{class:'evidence-hit'},el('h3',{dir:'auto'},c.source),
            el('blockquote',{dir:'auto'},c.quote),
            el('a',{href:'/factory/witness?'+new URLSearchParams({corpus:select.value,version:data.version_id,chunk:c.id}).toString()},'بررسی منشأ همین شاهد'),
            el('details',{},el('summary',{},'منشأ و محدودهٔ شاهد'),p(c.part||String(c.line)),p(`بازه: ${c.start}–${c.end}`),c.part_bbox&&p('مختصات اصل PDF: '+c.part_bbox.map(x=>Math.round(x)).join(', ')),c.part?.includes(':manual-transcription:')&&p('بازخوانی دستی صفحه؛ بازه Markdown است، بدون مختصات native.','notice'),c.part?.includes(':located-correction')&&p('بازه مربوط به Markdown بازبینی‌شده است؛ مختصات اصل سند حفظ شده‌اند.','notice'),hash(c.sha256))));
        }
      }catch(e){result.replaceChildren(p(e.message,'error'));}
      finally{submit.disabled=false;}
    }}},field('پیکرهٔ فعال',select),field('روش بازیابی',method),field('حداکثر شواهد',limit),field('پرسش یا عبارت',question),submit);
    root.append(el('div',{class:'grid'},panel(form,p('فقط نسخهٔ فعال خوانده می‌شود. برای پاسخ مدل از صفحهٔ چت استفاده کنید.','muted')),result));
  }
  api('state').then(state=>{
    const pages={'/':dashboard,'/factory/corpora':corpusPage,'/factory/upload':uploadPage,'/factory/review':reviewPage,'/factory/build':buildPage,'/factory/evidence':evidencePage};
    return pages[route](state);
  }).catch(e=>{root.replaceChildren(p(e.message,'error'));});
})();
