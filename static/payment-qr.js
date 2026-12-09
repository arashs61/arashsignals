// Local address-only QR rendering, shared by invoice UI and labeled admin preview.
(function(root,factory){
  const api=factory(root);if(typeof module==='object'&&module.exports)module.exports=api;
  else root.ArashPaymentQR=api;
})(typeof globalThis==='object'?globalThis:this,function(root){
  'use strict';
  function validWallet(wallet,network){
    return typeof wallet==='string'&&(network==='ERC20'?/^0x[0-9a-fA-F]{40}$/.test(wallet)&&!/^0x0{40}$/i.test(wallet):network==='TRC20'&&/^T[1-9A-HJ-NP-Za-km-z]{33}$/.test(wallet));
  }
  function createAddress(wallet,network,encoder=root.qrcode){
    if(!validWallet(wallet,network))throw new Error('invalid_payment_invoice');
    if(typeof encoder!=='function')throw new Error('qr_unavailable');
    const qr=encoder(0,'M');qr.addData(wallet,'Byte');qr.make();return qr;
  }
  function drawAddress(canvas,wallet,network,encoder=root.qrcode){
    const qr=createAddress(wallet,network,encoder),quiet=4,scale=6,count=qr.getModuleCount(),size=(count+quiet*2)*scale;
    canvas.width=size;canvas.height=size;const context=canvas.getContext('2d');
    if(!context)throw new Error('qr_unavailable');
    context.fillStyle='#ffffff';context.fillRect(0,0,size,size);context.fillStyle='#000000';
    for(let row=0;row<count;row++)for(let col=0;col<count;col++)if(qr.isDark(row,col))context.fillRect((col+quiet)*scale,(row+quiet)*scale,scale,scale);
    return canvas;
  }
  return Object.freeze({validWallet,createAddress,drawAddress});
});
